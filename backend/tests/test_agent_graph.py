"""
Graph-level tests for the tool-calling agent with a scripted (deterministic) model:
read tools, missing-value questions with choices, approval/reject, ambiguity, errors.
"""

import asyncio
import os
import sys
import uuid
from datetime import datetime, timedelta

import pytest

repo_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if repo_root not in sys.path:
    sys.path.insert(0, repo_root)

from app.models.contact import Contact
from app.models.deal import Deal
from app.models.enums import DealStage
from agents.orchestrator import runtime
from agents.orchestrator.llm import set_model_factory
from agents.orchestrator.stream import stream_turn
from agents.orchestrator.testing import ScriptedChatModel, say, tool_call, tools_call
from agents.tools.registry import ToolContext


@pytest.fixture(autouse=True)
def _scripted_runtime():
    runtime.use_memory_checkpointer(True)
    yield
    set_model_factory(None)
    runtime.use_memory_checkpointer(False)


def seed(db):
    deals = [
        Deal(
            title="TechCorp Platform",
            company="TechCorp",
            value=450000,
            stage=DealStage.NEGOTIATION,
            probability=80,
        ),
        Deal(
            title="HealthTech Diagnostics",
            company="HealthTech",
            value=780000,
            stage=DealStage.NEGOTIATION,
            probability=80,
        ),
        Deal(
            title="Small Co Pilot",
            company="SmallCo",
            value=20000,
            stage=DealStage.PROPOSAL,
            probability=60,
        ),
    ]
    contacts = [
        Contact(
            first_name="Sarah",
            last_name="Chen",
            email="sarah.chen@techcorp.com",
            company="TechCorp",
            job_title="VP Eng",
        ),
        Contact(
            first_name="Sarah",
            last_name="Okafor",
            email="sarah.o@healthtech.io",
            company="HealthTech",
            job_title="CFO",
        ),
        Contact(
            first_name="Dmitri",
            last_name="Volkov",
            email="dmitri@smallco.com",
            company="SmallCo",
        ),
    ]
    db.add_all(deals + contacts)
    db.commit()
    return deals, contacts


def run(coro):
    return asyncio.run(coro)


class Thread:
    """Drives one conversation: send(), then resume() while the agent is waiting."""

    def __init__(self, db, model):
        set_model_factory(lambda role: model)
        self.model = model
        self.ctx = ToolContext(db=db)
        self.thread_id = f"t-{uuid.uuid4().hex[:8]}"
        self.turn = 0

    async def _drain(self, **kw):
        graph = await runtime.get_graph()
        events = []
        async for ev in stream_turn(
            graph, thread_id=self.thread_id, ctx=self.ctx, model_name="scripted", **kw
        ):
            events.append(ev)
        return events

    async def send(self, text):
        self.turn += 1
        return await self._drain(user_message=text, turn=self.turn)

    async def resume(self, value):
        return await self._drain(resume=value)


def kinds(events):
    return [e["event"] for e in events]


def find(events, name):
    return [e["data"] for e in events if e["event"] == name]


def test_read_tool_then_answer_streams_tokens_and_steps(db_session):
    seed(db_session)
    model = ScriptedChatModel(
        script=[
            tool_call(
                "query_deals",
                {"stages": ["negotiation"], "sort_by": "value", "limit": 1},
                "c1",
            ),
            say("Your biggest negotiation deal is HealthTech Diagnostics at $780,000."),
        ]
    )

    async def flow():
        t = Thread(db_session, model)
        return await t.send("most valuable deal in negotiation?")

    events = run(flow())
    assert kinds(events)[-1] == "message_done"
    assert "HealthTech" in find(events, "message_done")[0]["text"]
    assert "".join(e["text"] for e in find(events, "token")).startswith("Your biggest")
    tool_steps = [
        s for s in find(events, "step") if s["kind"] == "tool" and s["status"] == "done"
    ]
    assert tool_steps and tool_steps[0]["name"] == "query_deals"
    assert tool_steps[0]["entities"][0]["label"] == "HealthTech Diagnostics"
    # the model saw real, capped data (total of ALL matches), not a table dump
    tool_msg = [m for m in model.seen[1] if getattr(m, "type", "") == "tool"][0]
    assert '"total_matches": 2' in tool_msg.content
    assert find(events, "telemetry")[0]["llm_calls"] == 2


def test_missing_values_ask_with_choices_then_approve_creates_deal(db_session):
    seed(db_session)
    model = ScriptedChatModel(
        script=[
            tool_call("create_deal", {"company": "Acme"}, "c1"),  # no value, no stage
            say("Created the Acme deal."),
        ]
    )

    def acme_count():
        return db_session.query(Deal).filter(Deal.company == "Acme").count()

    async def flow():
        t = Thread(db_session, model)
        e1 = await t.send("create a deal for Acme")
        n1 = acme_count()
        e2 = await t.resume({"value": "100000", "stage": "proposal"})
        n2 = acme_count()
        e3 = await t.resume({"decisions": [{"id": "c1", "approve": True}]})
        return e1, e2, e3, n1, n2

    e1, e2, e3, n1, n2 = run(flow())

    # 1) ONE question collecting everything that is missing, with real choices
    req = find(e1, "input_required")[0]["request"]
    assert {f["key"] for f in req["fields"]} == {"value", "stage"}
    stage = next(f for f in req["fields"] if f["key"] == "stage")
    assert {"prospecting", "qualification", "proposal", "negotiation"} <= {
        o["value"] for o in stage["options"]
    }
    assert next(f for f in req["fields"] if f["key"] == "value")["kind"] == "number"
    assert n1 == 0  # nothing written while asking

    # 2) answers -> approval card with the full payload, still nothing written
    actions = find(e2, "approval_required")[0]["actions"]
    assert actions[0]["tool"] == "create_deal" and actions[0]["kind"] == "create"
    fields = {f["key"]: f["value"] for f in actions[0]["fields"]}
    assert (
        fields["company"] == "Acme"
        and fields["stage"] == "proposal"
        and float(fields["value"]) == 100000
    )
    assert n2 == 0

    # 3) approve -> written, agent finishes the original task without retyping
    deal = db_session.query(Deal).filter(Deal.company == "Acme").one()
    assert (
        deal.value == 100000
        and deal.stage == DealStage.PROPOSAL
        and deal.title == "Acme Opportunity"
    )
    assert kinds(e3)[-1] == "message_done"


def test_reject_does_not_write_and_agent_is_told(db_session):
    seed(db_session)
    model = ScriptedChatModel(
        script=[
            tool_call(
                "create_deal",
                {"company": "Acme", "value": 5000, "stage": "prospecting"},
                "c1",
            ),
            say("Okay, I did not create it."),
        ]
    )

    async def flow():
        t = Thread(db_session, model)
        e1 = await t.send("create a 5k prospecting deal for Acme")
        e2 = await t.resume({"decisions": [{"id": "c1", "approve": False}]})
        return e1, e2

    e1, e2 = run(flow())
    assert find(e1, "approval_required")  # all values known: straight to approval
    assert db_session.query(Deal).filter(Deal.company == "Acme").count() == 0
    tool_msg = [m for m in model.seen[1] if getattr(m, "type", "") == "tool"][0]
    assert "declined" in tool_msg.content


def test_unique_name_hint_resolves_automatically_and_shows_diff(db_session):
    deals, _ = seed(db_session)
    model = ScriptedChatModel(
        script=[
            tool_call(
                "update_deal",
                {"deal_query": "HealthTech Diagnostics", "stage": "closed_won"},
                "c1",
            ),
            say("Marked won."),
        ]
    )

    async def flow():
        t = Thread(db_session, model)
        e1 = await t.send("mark healthtech diagnostics as won")
        e2 = await t.resume({"decisions": [{"id": "c1", "approve": True}]})
        return e1, e2

    e1, e2 = run(flow())
    assert not find(e1, "input_required")  # no question needed
    action = find(e1, "approval_required")[0]["actions"][0]
    assert (
        action["kind"] == "update"
        and action["target"]["label"] == "HealthTech Diagnostics"
    )
    diff = {d["key"]: d for d in action["diff"]}
    assert (
        diff["stage"]["from"] == "negotiation" and diff["stage"]["to"] == "closed_won"
    )
    db_session.expire_all()
    assert db_session.get(Deal, deals[1].id).stage == DealStage.CLOSED_WON


def test_ambiguous_contact_becomes_pick_list_with_details(db_session):
    _, contacts = seed(db_session)
    model = ScriptedChatModel(
        script=[
            tool_call(
                "send_email",
                {"contact_query": "Sarah", "subject": "Hi", "body": "Hello"},
                "c1",
            ),
            say("Sent."),
        ]
    )

    async def flow():
        t = Thread(db_session, model)
        e1 = await t.send("email Sarah hello")
        e2 = await t.resume({"contact_id": contacts[1].id})
        return e1, e2

    e1, e2 = run(flow())
    field = find(e1, "input_required")[0]["request"]["fields"][0]
    assert field["key"] == "contact_id" and field["kind"] == "entity"
    labels = {o["label"]: o["description"] for o in field["options"]}
    assert set(labels) == {"Sarah Chen", "Sarah Okafor"}
    assert "techcorp.com" in labels["Sarah Chen"] and "CFO" in labels["Sarah Okafor"]
    # chosen contact flows into an editable email approval card
    action = find(e2, "approval_required")[0]["actions"][0]
    assert action["kind"] == "email"
    to = next(f for f in action["fields"] if f["key"] == "to_address")
    assert to["value"] == "sarah.o@healthtech.io" and to["editable"]


def test_schedule_meeting_offers_free_slots_and_contact(db_session):
    _, contacts = seed(db_session)
    model = ScriptedChatModel(
        script=[
            tool_call("schedule_meeting", {"contact_query": "Dmitri"}, "c1"),
            say("ok"),
        ]
    )

    async def flow():
        t = Thread(db_session, model)
        return await t.send("schedule a demo with Dmitri")

    e1 = run(flow())
    req = find(e1, "input_required")[0]["request"]
    assert [f["key"] for f in req["fields"]] == [
        "start"
    ]  # Dmitri was auto-resolved (unique match)
    slots = req["fields"][0]["options"]
    assert 1 <= len(slots) <= 3 and all(
        datetime.fromisoformat(s["value"]) > datetime.now() for s in slots
    )


def test_ask_user_tool_interrupts_and_answer_returns_to_model(db_session):
    seed(db_session)
    model = ScriptedChatModel(
        script=[
            tool_call(
                "ask_user",
                {
                    "question": "What kind of follow-up?",
                    "fields": [
                        {
                            "key": "action",
                            "label": "Follow-up type",
                            "options": [
                                {"value": "email", "label": "Email"},
                                {"value": "meeting", "label": "Meeting"},
                            ],
                        }
                    ],
                },
                "c1",
            ),
            say("Got it: email."),
        ]
    )

    async def flow():
        t = Thread(db_session, model)
        e1 = await t.send("follow up with Sarah")
        e2 = await t.resume({"action": "email"})
        return e1, e2

    e1, e2 = run(flow())
    assert (
        find(e1, "input_required")[0]["request"]["question"]
        == "What kind of follow-up?"
    )
    tool_msg = [m for m in model.seen[1] if getattr(m, "type", "") == "tool"][0]
    assert '"action": "email"' in tool_msg.content
    assert kinds(e2)[-1] == "message_done"


def test_pronoun_follow_up_uses_active_entity_in_prompt(db_session):
    seed(db_session)
    model = ScriptedChatModel(
        script=[
            tool_call("query_deals", {"stages": ["negotiation"], "limit": 1}, "c1"),
            say("HealthTech Diagnostics, $780,000."),
            say("It is in negotiation."),
        ]
    )

    async def flow():
        t = Thread(db_session, model)
        await t.send("biggest deal in negotiation?")
        return await t.send("what stage is it in?")

    run(flow())
    third_call_system = model.seen[2][0].content
    assert (
        "HealthTech Diagnostics (id" in third_call_system
    )  # 'it' resolves to the single focused deal


def test_llm_unavailable_is_an_explicit_error_not_fake_output(db_session):
    seed(db_session)
    set_model_factory(None)
    from app.config import settings

    original = settings.OPENROUTER_API_KEY
    settings.OPENROUTER_API_KEY = ""
    try:

        async def flow():
            ctx = ToolContext(db=db_session)
            graph = await runtime.get_graph()
            return [
                e
                async for e in stream_turn(
                    graph,
                    thread_id="x1",
                    ctx=ctx,
                    model_name="m",
                    user_message="hi",
                    turn=1,
                )
            ]

        events = run(flow())
    finally:
        settings.OPENROUTER_API_KEY = original
    assert kinds(events) == ["step", "error"] or kinds(events)[-1] == "error"
    assert find(events, "error")[0]["code"] == "llm_unavailable"
    assert "message_done" not in kinds(events)


def test_tool_budget_stops_runaway_loops(db_session):
    seed(db_session)
    from app.config import settings

    old = settings.AGENT_MAX_TOOL_CALLS
    settings.AGENT_MAX_TOOL_CALLS = 3
    try:
        script = [tools_call([("pipeline_summary", {}, f"c{i}")]) for i in range(6)] + [
            say("Done with what I have.")
        ]
        model = ScriptedChatModel(script=script)

        async def flow():
            t = Thread(db_session, model)
            return await t.send("loop forever")

        events = run(flow())
    finally:
        settings.AGENT_MAX_TOOL_CALLS = old
    assert kinds(events)[-1] == "message_done"
    ok_calls = [
        s for s in find(events, "step") if s["kind"] == "tool" and s["status"] == "done"
    ]
    assert len(ok_calls) == 3


def test_model_gets_one_chance_to_fill_gaps_from_conversation_before_any_form(
    db_session,
):
    """'try again' after an earlier answer: the model re-supplies the email, so the user is NOT asked again."""
    seed(db_session)
    model = ScriptedChatModel(
        script=[
            say(
                "Sure, tell me who."
            ),  # turn 1: some earlier conversation containing the email
            tool_call(
                "create_contact", {"first_name": "Priya", "last_name": "Nair"}, "c1"
            ),  # model forgets the email
            tool_call(
                "create_contact",
                {"first_name": "Priya", "last_name": "Nair", "email": "priya@acme.io"},
                "c2",
            ),  # after the bounce
            say("Added Priya."),
        ]
    )

    async def flow():
        t = Thread(db_session, model)
        await t.send("Priya Nair's email is priya@acme.io")
        return await t.send("add her as a contact")

    events = run(flow())
    assert not find(events, "input_required")  # no form: the model fixed its own call
    actions = find(events, "approval_required")[0]["actions"]
    assert {f["key"]: f["value"] for f in actions[0]["fields"]}[
        "email"
    ] == "priya@acme.io"


def test_form_still_appears_when_the_value_was_never_given(db_session):
    seed(db_session)
    model = ScriptedChatModel(
        script=[
            say("Hello."),
            tool_call(
                "create_contact", {"first_name": "Ravi", "last_name": "Rao"}, "c1"
            ),
            tool_call(
                "create_contact", {"first_name": "Ravi", "last_name": "Rao"}, "c2"
            ),  # genuinely unknown -> unchanged
        ]
    )

    async def flow():
        t = Thread(db_session, model)
        await t.send("hi")
        return await t.send("add Ravi Rao as a contact")

    events = run(flow())
    req = find(events, "input_required")[0]["request"]
    assert [f["key"] for f in req["fields"]] == ["email"]
