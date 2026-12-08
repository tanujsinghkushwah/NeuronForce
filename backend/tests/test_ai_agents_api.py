"""
API tests for the conversational agent: SSE streaming, approval over HTTP, persistence, ownership/auth.
Uses a scripted model, so no network or cost.
"""

import json
import os
import sys

import pytest

repo_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if repo_root not in sys.path:
    sys.path.insert(0, repo_root)

from app.config import settings
from app.models.agent import AgentThread
from app.models.contact import Contact
from app.models.deal import Deal
from app.models.enums import DealStage
from agents.orchestrator import runtime
from agents.orchestrator.llm import set_model_factory
from agents.orchestrator.testing import ScriptedChatModel, say, tool_call

BASE = "/api/ai-agents"


@pytest.fixture(autouse=True)
def _scripted_runtime():
    runtime.use_memory_checkpointer(True)
    yield
    set_model_factory(None)
    runtime.use_memory_checkpointer(False)


def use_script(script):
    model = ScriptedChatModel(script=script)
    set_model_factory(lambda role: model)
    return model


def parse_sse(text):
    events = []
    for block in text.strip().split("\n\n"):
        if not block.strip():
            continue
        name = data = None
        for line in block.split("\n"):
            if line.startswith("event: "):
                name = line[7:]
            elif line.startswith("data: "):
                data = json.loads(line[6:])
        events.append((name, data))
    return events


def names(events):
    return [n for n, _ in events]


def new_thread(client, headers=None):
    r = client.post(f"{BASE}/threads", json={}, headers=headers or {})
    assert r.status_code == 200, r.text
    return r.json()["id"]


def login(client, email):
    r = client.post(
        "/api/auth/google",
        json={
            "email": email,
            "full_name": email.split("@")[0].title(),
            "sub": f"sub_{email}",
        },
    )
    assert r.status_code == 200, r.text
    return {"Authorization": f"Bearer {r.json()['access_token']}"}


def test_capabilities_lists_registry_tools(client):
    data = client.get(f"{BASE}/capabilities").json()
    tool_names = {t["name"] for d in data["domains"] for t in d["tools"]}
    assert {
        "query_deals",
        "update_deal",
        "send_email",
        "ask_user",
        "query_tickets",
        "get_timeline",
    } <= tool_names
    risks = {t["name"]: t["risk"] for d in data["domains"] for t in d["tools"]}
    assert (
        risks["send_email"] == "external"
        and risks["create_deal"] == "write"
        and risks["query_deals"] == "read"
    )


def test_message_streams_sse_and_conversation_is_persisted(client, db_session):
    db_session.add(
        Deal(
            title="Big One",
            company="BigCo",
            value=900000,
            stage=DealStage.NEGOTIATION,
            probability=80,
        )
    )
    db_session.commit()
    use_script(
        [
            tool_call("query_deals", {"limit": 1}, "c1"),
            say("The top deal is Big One at $900,000."),
        ]
    )
    tid = new_thread(client)

    r = client.post(f"{BASE}/threads/{tid}/messages", json={"message": "top deal?"})
    assert r.status_code == 200
    assert r.headers["content-type"].startswith("text/event-stream")
    events = parse_sse(r.text)
    assert names(events)[0] == "thread"
    assert (
        "token" in names(events)
        and "step" in names(events)
        and names(events)[-1] == "message_done"
    )

    # reload: history + steps come from the checkpoint; thread title/preview were updated
    t = client.get(f"{BASE}/threads/{tid}").json()
    assert [m["role"] for m in t["messages"]] == ["user", "assistant"]
    assert "Big One" in t["messages"][1]["text"]
    assert any(s["name"] == "query_deals" for s in t["messages"][1]["steps"])
    assert t["title"] == "top deal?" and t["pending"] is None
    assert client.get(f"{BASE}/threads").json()[0]["id"] == tid


def test_approval_flow_over_http_and_resume_when_nothing_pending(client, db_session):
    use_script(
        [
            tool_call(
                "create_deal",
                {"company": "Acme", "value": 12000, "stage": "qualification"},
                "c1",
            ),
            say("Created."),
        ]
    )
    tid = new_thread(client)
    first = parse_sse(
        client.post(
            f"{BASE}/threads/{tid}/messages", json={"message": "make an Acme deal"}
        ).text
    )
    assert names(first)[-2:] == [
        "approval_required",
        "telemetry",
    ] or "approval_required" in names(first)
    assert db_session.query(Deal).filter(Deal.company == "Acme").count() == 0

    # page reload while waiting: pending approval is still available
    assert (
        client.get(f"{BASE}/threads/{tid}").json()["pending"]["type"]
        == "approval_required"
    )

    done = parse_sse(
        client.post(
            f"{BASE}/threads/{tid}/resume",
            json={"decisions": [{"id": "c1", "approve": True}]},
        ).text
    )
    assert names(done)[-1] == "message_done"
    assert db_session.query(Deal).filter(Deal.company == "Acme").count() == 1

    nothing = client.post(f"{BASE}/threads/{tid}/resume", json={"decisions": []})
    assert nothing.status_code == 409


def test_new_message_while_waiting_closes_out_old_request_cleanly(client, db_session):
    use_script(
        [
            tool_call(
                "create_deal",
                {"company": "Acme", "value": 1, "stage": "prospecting"},
                "c1",
            ),
            say("(never reached)"),
            say("Sure, moving on."),
        ]
    )
    tid = new_thread(client)
    client.post(f"{BASE}/threads/{tid}/messages", json={"message": "make an Acme deal"})
    r = client.post(
        f"{BASE}/threads/{tid}/messages", json={"message": "never mind, what's up"}
    )
    events = parse_sse(r.text)
    assert "error" not in names(events) and names(events)[-1] == "message_done"
    assert db_session.query(Deal).filter(Deal.company == "Acme").count() == 0


def test_llm_down_returns_error_event_not_fake_reply(client):
    settings_key = settings.OPENROUTER_API_KEY
    settings.OPENROUTER_API_KEY = ""
    try:
        tid = new_thread(client)
        events = parse_sse(
            client.post(
                f"{BASE}/threads/{tid}/messages", json={"message": "hello"}
            ).text
        )
    finally:
        settings.OPENROUTER_API_KEY = settings_key
    assert names(events)[-1] == "error"
    assert dict(events)["error"]["code"] == "llm_unavailable"


def test_auth_required_and_threads_are_private(client, monkeypatch):
    monkeypatch.setattr(settings, "AGENT_REQUIRE_AUTH", True)
    assert client.get(f"{BASE}/threads").status_code == 401

    alice = login(client, "alice@example.com")
    bob = login(client, "bob@example.com")
    tid = new_thread(client, alice)
    assert client.get(f"{BASE}/threads/{tid}", headers=alice).status_code == 200
    assert client.get(f"{BASE}/threads/{tid}", headers=bob).status_code == 404
    assert (
        client.post(
            f"{BASE}/threads/{tid}/messages", json={"message": "hi"}, headers=bob
        ).status_code
        == 404
    )
    assert client.delete(f"{BASE}/threads/{tid}", headers=bob).status_code == 404
    assert client.get(f"{BASE}/threads", headers=bob).json() == []
    assert client.delete(f"{BASE}/threads/{tid}", headers=alice).status_code == 200
    assert client.get(f"{BASE}/threads/{tid}", headers=alice).status_code == 404


def test_chat_wrapper_runs_a_turn_without_streaming(client, db_session):
    db_session.add(
        Contact(first_name="Ana", last_name="Lopez", email="ana@x.io", company="X")
    )
    db_session.commit()
    use_script(
        [tool_call("search_entities", {"query": "Ana"}, "c1"), say("Found Ana Lopez.")]
    )
    r = client.post(f"{BASE}/chat", json={"message": "find Ana"})
    body = r.json()
    assert body["status"] == "completed" and "Ana" in body["reply"]
    assert any(s["name"] == "search_entities" for s in body["steps"])
    assert body["telemetry"]["llm_calls"] == 2
