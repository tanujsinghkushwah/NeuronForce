"""Unit tests for registry tools: filters, caps/totals, validation, writes and failure isolation."""

import os
import sys
from datetime import datetime, timedelta

import pytest

repo_root = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
if repo_root not in sys.path:
    sys.path.insert(0, repo_root)

from app.models.activity import Activity
from app.models.calendar import CalendarEvent
from app.models.contact import Contact
from app.models.deal import Deal
from app.models.enums import ActivityType, DealStage, LeadStatus
from app.models.ticket import Ticket, TicketPriority, TicketStatus
from agents.tools.registry import ToolContext, all_tools, get_tool, validate_args
from agents.tools.resolvers import resolve_missing


def call(db, name, **args):
    spec = get_tool(name)
    model, err = validate_args(spec, args)
    assert err is None, err
    return spec.fn(ToolContext(db=db), model)


@pytest.fixture
def crm(db_session):
    db = db_session
    deals = [
        Deal(
            title=f"Deal {i}",
            company=f"Co{i % 3}",
            value=10000 * (i + 1),
            stage=DealStage.NEGOTIATION if i % 2 else DealStage.PROPOSAL,
            probability=50,
            owner="Tanuj" if i < 3 else "Maya",
            expected_close_date=datetime.now() + timedelta(days=10 * i),
        )
        for i in range(8)
    ]
    c1 = Contact(
        first_name="Ana",
        last_name="Lopez",
        email="ana@co0.com",
        company="Co0",
        lead_score=90,
        lead_status=LeadStatus.QUALIFIED,
    )
    c2 = Contact(
        first_name="Bo",
        last_name="Chan",
        email="bo@co1.com",
        company="Co1",
        lead_score=40,
    )
    db.add_all(deals + [c1, c2])
    db.commit()
    return db, deals, c1, c2


def test_every_tool_has_valid_schema_and_unique_name():
    tools = all_tools()
    assert len({t.name for t in tools}) == len(tools) >= 30
    for t in tools:
        schema = t.openai_schema()["function"]
        assert t.description and schema["parameters"]["type"] == "object"
        assert t.risk in ("read", "write", "external")
        for req in t.required:  # every required field must exist on the args model
            assert req in t.args_model.model_fields, (t.name, req)
        if t.risk != "read" and t.name != "ask_user":
            assert t.required, f"write tool {t.name} must declare required values"


def test_query_deals_filters_sorts_and_reports_totals_beyond_limit(crm):
    db, deals, *_ = crm
    res = call(db, "query_deals", stages=["negotiation"], sort_by="value", limit=2)
    assert res.data["total_matches"] == 4 and res.data["returned"] == 2
    assert [d["value"] for d in res.data["deals"]] == sorted(
        (d["value"] for d in res.data["deals"]), reverse=True
    )
    assert res.data["total_value"] == sum(
        d.value for d in deals if d.stage == DealStage.NEGOTIATION
    )

    assert (
        call(db, "query_deals", min_value=60000, owner="maya").data["total_matches"]
        == 3
    )
    assert (
        call(
            db,
            "query_deals",
            closing_before=(datetime.now() + timedelta(days=21)).date().isoformat(),
        ).data["total_matches"]
        == 3
    )
    assert (
        call(db, "query_deals", limit=999).data["returned"] == 8
    )  # capped, never unbounded
    bad = call(db, "query_deals", stages=["nope"])
    assert not bad.ok and "Valid" in bad.error


def test_pipeline_summary_groups_and_weights(crm):
    db, deals, *_ = crm
    res = call(db, "pipeline_summary", group_by="stage")
    groups = {g["group"]: g for g in res.data["groups"]}
    assert groups["negotiation"]["deals"] == 4 and groups["proposal"]["deals"] == 4
    assert res.data["total_value"] == sum(d.value for d in deals)
    assert res.data["weighted_forecast"] == pytest.approx(
        sum(d.value for d in deals) * 0.5
    )


def test_search_returns_all_scored_candidates_not_first(crm):
    db, _, c1, c2 = crm
    db.add(
        Contact(first_name="Ana", last_name="Maria", email="ana.m@zz.com", company="ZZ")
    )
    db.commit()
    res = call(db, "search_entities", query="Ana", types=["contact"])
    assert {c["name"] for c in res.data["contacts"]} == {"Ana Lopez", "Ana Maria"}
    assert (
        call(db, "search_entities", query="Ana Lopez", types=["contact"]).data[
            "contacts"
        ][0]["score"]
        == 1.0
    )


def test_unique_hint_autofills_but_ambiguity_asks(crm):
    db, _, c1, _ = crm
    spec = get_tool("update_contact")
    ctx = ToolContext(db=db)
    args, req = resolve_missing(
        spec, {"contact_query": "Ana Lopez", "job_title": "CTO"}, ctx
    )
    assert req is None and args["contact_id"] == c1.id

    db.add(Contact(first_name="Ana", last_name="Maria", email="ana.m@zz.com"))
    db.commit()
    args, req = resolve_missing(spec, {"contact_query": "Ana", "job_title": "CTO"}, ctx)
    assert req is not None and len(req.fields[0].options) == 2

    # nothing matched: falls back to recent records instead of an empty list
    _, req = resolve_missing(spec, {"contact_query": "zzzzqq"}, ctx)
    assert req.fields[0].options


def test_tickets_sla_and_events_window_and_timeline(crm):
    db, deals, c1, _ = crm
    now = datetime.now()
    db.add_all(
        [
            Ticket(
                ticket_number="TKT-1",
                title="Late",
                status=TicketStatus.OPEN,
                priority=TicketPriority.HIGH,
                sla_due_at=now - timedelta(hours=3),
                contact_id=c1.id,
            ),
            Ticket(
                ticket_number="TKT-2",
                title="Fine",
                status=TicketStatus.OPEN,
                priority=TicketPriority.LOW,
                sla_due_at=now + timedelta(hours=3),
            ),
            Ticket(
                ticket_number="TKT-3",
                title="Done late",
                status=TicketStatus.RESOLVED,
                priority=TicketPriority.LOW,
                sla_due_at=now - timedelta(hours=9),
            ),
            CalendarEvent(
                title="Soon",
                start_time=now + timedelta(days=2),
                end_time=now + timedelta(days=2, hours=1),
            ),
            CalendarEvent(
                title="Far",
                start_time=now + timedelta(days=40),
                end_time=now + timedelta(days=40, hours=1),
            ),
            CalendarEvent(
                title="Past",
                start_time=now - timedelta(days=3),
                end_time=now - timedelta(days=3) + timedelta(hours=1),
            ),
            Activity(type=ActivityType.CALL, subject="Intro", contact_id=c1.id),
            Activity(type=ActivityType.EMAIL, subject="Proposal", contact_id=c1.id),
        ]
    )
    db.commit()
    breached = call(db, "query_tickets", sla_breached=True)
    assert [t["number"] for t in breached.data["tickets"]] == [
        "TKT-1"
    ]  # resolved tickets never count as breached
    assert {e["title"] for e in call(db, "list_events").data["events"]} == {
        "Soon"
    }  # default window: next 14 days
    tl = call(
        db,
        "get_timeline",
        entity_type="contact",
        entity_id=c1.id,
        activity_types=["email"],
    )
    assert [a["subject"] for a in tl.data["activities"]] == ["Proposal"]


def test_update_contact_and_duplicate_email_and_no_change(crm):
    db, _, c1, _ = crm
    res = call(
        db, "update_contact", contact_id=c1.id, job_title="CTO", lead_status="converted"
    )
    assert res.ok and "job title → CTO" in res.summary
    db.refresh(c1)
    assert c1.job_title == "CTO" and c1.lead_status == LeadStatus.CONVERTED
    assert not call(
        db, "update_contact", contact_id=c1.id
    ).ok  # nothing to change is an error, not a silent no-op
    dup = call(db, "create_contact", first_name="X", last_name="Y", email="ana@co0.com")
    assert (
        dup.ok
        and dup.data["already_existed"]
        and db.query(Contact).filter(Contact.email == "ana@co0.com").count() == 1
    )


def test_update_deal_stage_sets_probability_and_close_date(crm):
    db, deals, *_ = crm
    res = call(db, "update_deal", deal_id=deals[0].id, stage="closed won")
    db.refresh(deals[0])
    assert (
        res.ok
        and deals[0].stage == DealStage.CLOSED_WON
        and deals[0].probability == 100
        and deals[0].actual_close_date
    )
    assert not call(db, "update_deal", deal_id=999999, stage="proposal").ok


def test_schedule_and_cancel_meeting_require_parseable_time(crm):
    db, _, c1, _ = crm
    bad = call(db, "schedule_meeting", start="whenever", contact_id=c1.id)
    assert not bad.ok
    ok = call(
        db,
        "schedule_meeting",
        start=(datetime.now() + timedelta(days=1)).strftime("%Y-%m-%dT14:00"),
        contact_id=c1.id,
    )
    assert ok.ok and "Meeting with Ana Lopez" in ok.summary
    ev = db.query(CalendarEvent).one()
    assert (
        ev.end_time - ev.start_time == timedelta(minutes=45)
        and "ana@co0.com" in ev.attendees
    )
    assert call(db, "cancel_meeting", event_id=ev.id).ok
    assert db.query(CalendarEvent).count() == 0


def test_send_email_uses_service_and_requires_an_address(crm, monkeypatch):
    db, _, c1, _ = crm
    sent = {}

    def fake_send(**kw):
        sent.update(kw)
        return {
            "success": True,
            "sent_live": True,
            "delivery_status": "Delivered live",
            "activity_id": 7,
        }

    monkeypatch.setattr("agents.tools.email_tools.send_email_message", fake_send)
    res = call(db, "send_email", contact_id=c1.id, subject="Hi", body="Body")
    assert (
        res.ok
        and sent["to_email"] == "ana@co0.com"
        and sent["contact_id"] == c1.id
        and res.data["sent_live"]
    )
    custom = call(db, "send_email", to_address="x@y.com", subject="S", body="B")
    assert sent["to_email"] == "x@y.com" and custom.ok

    nomail = Contact(first_name="No", last_name="Mail")
    db.add(nomail)
    db.commit()
    assert not call(db, "send_email", contact_id=nomail.id, subject="S", body="B").ok


def test_analysis_tools_fail_loudly_when_llm_down(crm, monkeypatch):
    db, deals, c1, _ = crm
    monkeypatch.setattr("agents.tools.analysis.call_llm_json", lambda *a, **k: None)
    for name, args in [
        ("score_lead", {"contact_id": c1.id}),
        ("assess_deal_risk", {"deal_id": deals[0].id}),
        ("draft_email", {"contact_id": c1.id, "goal": "hi"}),
    ]:
        res = call(db, name, **args)
        assert not res.ok and "unavailable" in res.error  # never canned "analysis"


def test_analysis_tool_sends_focused_context_and_returns_data(crm, monkeypatch):
    db, deals, c1, _ = crm
    captured = {}

    def fake(system, user, *a, **k):
        captured["user"] = user
        return {
            "data": {"score": 91, "tier": "hot"},
            "model": "m",
            "latency_ms": 5,
            "usage": {},
        }

    monkeypatch.setattr("agents.tools.analysis.call_llm_json", fake)
    res = call(db, "score_lead", contact_id=c1.id)
    assert res.ok and res.data["score"] == 91
    assert (
        "ana@co0.com" in captured["user"] and "Deal 7" not in captured["user"]
    )  # this contact only, not the table
