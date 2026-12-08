"""
Eval scenarios for the tool-calling agent.

Every scenario runs against a fresh, freshly seeded SQLite copy (never the dev DB) with email mocked.

* fake mode (CI): ``script`` is the scripted model's sequence of replies. It verifies the platform:
  tool plumbing, missing-value questions, approvals, DB effects, memory, error handling.
* live mode (``--live``): the real model decides; ``script`` is ignored. It verifies the model's
  tool choices against the same expectations (``expect_tools`` etc.).

``answers``: replies to questions in order: a dict, or ``"auto"`` (pick the suggested/first option).
``approvals``: one entry per approval card, in order: True (approve), False (reject), or a dict of edited args.
"""

from __future__ import annotations

import json
from dataclasses import dataclass, field
from typing import Any, Callable, Dict, List, Optional, Union

from agents.orchestrator.testing import say, tool_call, tools_call

from app.models.activity import Activity
from app.models.calendar import CalendarEvent
from app.models.contact import Contact
from app.models.deal import Deal
from app.models.enums import DealStage
from app.models.ticket import Ticket, TicketStatus


@dataclass
class Scenario:
    id: str
    category: str
    prompt: str
    script: List[Any] = field(default_factory=list)
    followups: List[str] = field(default_factory=list)
    answers: Union[str, List[Union[Dict[str, Any], str]]] = field(default_factory=list)
    approvals: List[Union[bool, Dict[str, Any]]] = field(default_factory=list)
    expect_tools: List[str] = field(
        default_factory=list
    )  # each must have run successfully
    forbid_tools: List[str] = field(default_factory=list)  # must never be called
    expect_asked: Optional[bool] = (
        None  # at least one input_required (True) / none (False)
    )
    expect_approval: Optional[bool] = None
    reply_contains: List[str] = field(
        default_factory=list
    )  # case-insensitive, final reply
    system_contains: List[str] = field(
        default_factory=list
    )  # fake mode: last LLM system prompt
    expect_emails: Optional[int] = None  # number of emails handed to the email service
    seed: Optional[Callable[[Any], None]] = None  # extra data for this scenario
    check_db: Optional[Callable[[Any], Any]] = None  # post-condition on the database
    note: str = ""


def _last_tool_json(messages: list) -> dict:
    for m in reversed(messages):
        if getattr(m, "type", "") == "tool":
            return json.loads(m.content)
    return {}


def _add_second_sarah(db) -> None:
    db.add(
        Contact(
            first_name="Sarah",
            last_name="Mitchell",
            email="sarah.mitchell@northwind.io",
            company="Northwind",
            job_title="CFO",
        )
    )
    db.commit()


def _deal(db, **kw) -> Optional[Deal]:
    return db.query(Deal).filter_by(**kw).first()


SCENARIOS: List[Scenario] = [
    # ── Reads: precise questions the old fixed-intent planner could not answer ──────────────────
    Scenario(
        id="read_top_deals",
        category="read",
        prompt="What are my 3 biggest open deals?",
        script=[
            tool_call(
                "query_deals", {"open_only": True, "sort_by": "value", "limit": 3}
            ),
            say("Your three biggest open deals are listed above."),
        ],
        expect_tools=["query_deals"],
        expect_approval=False,
        expect_asked=False,
    ),
    Scenario(
        id="read_filtered_stage_and_value",
        category="read",
        prompt="Show deals in negotiation over $200k",
        script=[
            tool_call("query_deals", {"stages": ["negotiation"], "min_value": 200000}),
            say("Here are the negotiation deals above $200k."),
        ],
        expect_tools=["query_deals"],
        forbid_tools=["update_deal", "create_deal"],
    ),
    Scenario(
        id="read_pipeline_breakdown",
        category="read",
        prompt="Break down the pipeline by stage",
        script=[
            tool_call("pipeline_summary", {"group_by": "stage"}),
            say("Pipeline by stage is summarised above."),
        ],
        expect_tools=["pipeline_summary"],
    ),
    Scenario(
        id="read_sla_breaches",
        category="read",
        prompt="Which open tickets have breached their SLA?",
        script=[
            tool_call(
                "query_tickets",
                {"statuses": ["open", "in_progress"], "sla_breached": True},
            ),
            say("These tickets are past their SLA."),
        ],
        expect_tools=["query_tickets"],
    ),
    Scenario(
        id="read_week_calendar",
        category="read",
        prompt="What meetings do I have in the next 7 days?",
        script=[tool_call("list_events", {}), say("Here are your upcoming meetings.")],
        expect_tools=["list_events"],
    ),
    Scenario(
        id="read_hot_leads",
        category="read",
        prompt="Who are my highest scoring leads?",
        script=[
            tool_call("query_contacts", {"sort_by": "lead_score", "limit": 5}),
            say("Your top leads are listed."),
        ],
        expect_tools=["query_contacts"],
    ),
    Scenario(
        id="read_contact_history_two_steps",
        category="read",
        prompt="What happened with Sarah Chen recently?",
        script=[
            tool_call("search_entities", {"query": "Sarah Chen", "types": ["contact"]}),
            lambda msgs: tool_call(
                "get_timeline",
                {
                    "entity_type": "contact",
                    "entity_id": _last_tool_json(msgs)["data"]["contacts"][0]["id"],
                    "since_days": 60,
                },
            ),
            say("Sarah Chen's recent activity is summarised above."),
        ],
        expect_tools=[
            "search_entities"
        ],  # live models may use get_contact/get_timeline interchangeably
        reply_contains=["Sarah"],
    ),
    Scenario(
        id="read_unknown_record_is_reported",
        category="read",
        prompt="Show me deal 999999",
        script=[
            tool_call("get_deal", {"deal_id": 999999}),
            say("I could not find deal 999999."),
        ],
        expect_tools=[],  # the tool fails; the agent must report, not crash
        reply_contains=["could not find|not found|no deal"],
    ),
    Scenario(
        id="memory_pronoun_follow_up",
        category="memory",
        prompt="What's my single biggest open deal?",
        followups=["what stage is it in?"],
        script=[
            tool_call(
                "query_deals", {"open_only": True, "sort_by": "value", "limit": 1}
            ),
            say("It is the biggest open deal."),
            say("It is in the stage shown above."),
        ],
        expect_tools=["query_deals"],
        system_contains=["Current conversation focus", "deal:"],
    ),
    # ── Writes: missing values become choices; every change needs approval ───────────────────────
    Scenario(
        id="write_create_deal_missing_fields",
        category="write",
        prompt="Create a deal for Acme Corp",
        script=[
            tool_call("create_deal", {"company": "Acme Corp"}),
            say("Created the Acme Corp deal."),
        ],
        answers=[{"value": "75000", "stage": "proposal"}],
        approvals=[True],
        expect_tools=["create_deal"],
        expect_asked=True,
        expect_approval=True,
        check_db=lambda db: (d := _deal(db, company="Acme Corp")) is not None
        and d.value == 75000
        and d.stage == DealStage.PROPOSAL,
    ),
    Scenario(
        id="write_create_deal_complete_skips_questions",
        category="write",
        prompt="Create a $220,000 deal for Acme Corp in proposal stage",
        script=[
            tool_call(
                "create_deal",
                {"company": "Acme Corp", "value": 220000, "stage": "proposal"},
            ),
            say("Done."),
        ],
        approvals=[True],
        expect_tools=["create_deal"],
        expect_asked=False,
        expect_approval=True,
        check_db=lambda db: (d := _deal(db, company="Acme Corp")) is not None
        and d.value == 220000,
    ),
    Scenario(
        id="write_reject_changes_nothing",
        category="write",
        prompt="Create a $5,000 deal for Rejectable Ltd in prospecting",
        script=[
            tool_call(
                "create_deal",
                {"company": "Rejectable Ltd", "value": 5000, "stage": "prospecting"},
            ),
            say("Okay, I did not create it."),
        ],
        approvals=[False],
        forbid_tools=["create_deal"],
        expect_approval=True,
        check_db=lambda db: bool(_deal(db, company="Rejectable Ltd") is None),
    ),
    Scenario(
        id="write_user_edits_value_on_approval_card",
        category="write",
        prompt="Create a $10,000 deal for Edit Corp in qualification",
        script=[
            tool_call(
                "create_deal",
                {"company": "Edit Corp", "value": 10000, "stage": "qualification"},
            ),
            say("Created."),
        ],
        approvals=[{"value": 12500}],
        expect_tools=["create_deal"],
        check_db=lambda db: (d := _deal(db, company="Edit Corp")) is not None
        and d.value == 12500,
    ),
    Scenario(
        id="write_update_deal_stage_by_name",
        category="write",
        prompt="Move the HealthTech AI Diagnostics deal to closed won",
        script=[
            tool_call(
                "update_deal",
                {"deal_query": "HealthTech AI Diagnostics", "stage": "closed_won"},
            ),
            say("Marked as won."),
        ],
        approvals=[True],
        expect_tools=["update_deal"],
        expect_asked=False,
        expect_approval=True,
        check_db=lambda db: (
            d := db.query(Deal)
            .filter(Deal.title.ilike("%HealthTech AI Diagnostics%"))
            .first()
        )
        is not None
        and d.stage == DealStage.CLOSED_WON,
    ),
    Scenario(
        id="write_create_contact_asks_for_email",
        category="write",
        prompt="Add a new lead David Vance",
        script=[
            tool_call("create_contact", {"first_name": "David", "last_name": "Vance"}),
            say("Added David Vance."),
        ],
        answers=[{"email": "david@cyberdyne.io"}],
        approvals=[True],
        expect_tools=["create_contact"],
        expect_asked=True,
        check_db=lambda db: db.query(Contact)
        .filter_by(email="david@cyberdyne.io")
        .first()
        is not None,
    ),
    Scenario(
        id="write_schedule_meeting_offers_free_slots",
        category="write",
        prompt="Schedule a demo with Sarah Chen",
        script=[
            tool_call(
                "schedule_meeting",
                {"contact_query": "Sarah Chen", "title": "Product demo"},
            ),
            say("Demo booked."),
        ],
        answers="auto",
        approvals=[True],
        expect_tools=["schedule_meeting"],
        expect_asked=True,
        check_db=lambda db: db.query(CalendarEvent)
        .filter(CalendarEvent.title.ilike("%demo%"))
        .first()
        is not None,
    ),
    Scenario(
        id="memory_retry_reuses_details_from_earlier_turns",
        category="memory",
        prompt="Priya Nair's email is priya.nair@acme-labs.io",
        followups=["Add her as a contact"],
        script=[
            say("Noted."),
            tool_call(
                "create_contact", {"first_name": "Priya", "last_name": "Nair"}
            ),  # model forgets the email
            tool_call(
                "create_contact",
                {
                    "first_name": "Priya",
                    "last_name": "Nair",
                    "email": "priya.nair@acme-labs.io",
                },
            ),
            say("Added Priya Nair."),
        ],
        approvals=[True],
        expect_tools=["create_contact"],
        expect_asked=False,  # the email is already in the conversation: never ask again
        check_db=lambda db: db.query(Contact)
        .filter_by(email="priya.nair@acme-labs.io")
        .first()
        is not None,
    ),
    Scenario(
        id="write_ambiguous_contact_is_a_pick_list",
        category="write",
        prompt="Log a call with Sarah: discussed pricing",
        script=[
            tool_call(
                "log_activity",
                {
                    "type": "call",
                    "subject": "Pricing discussion",
                    "contact_query": "Sarah",
                },
            ),
            say("Logged the call."),
        ],
        seed=_add_second_sarah,
        answers="auto",
        approvals=[True],
        expect_tools=["log_activity"],
        expect_asked=True,  # two Sarahs: the user must choose
        check_db=lambda db: db.query(Activity)
        .filter_by(subject="Pricing discussion")
        .first()
        is not None,
    ),
    Scenario(
        id="write_update_ticket_status",
        category="write",
        prompt="Mark ticket TKT-0001 as resolved",
        script=[
            tool_call(
                "update_ticket", {"ticket_query": "TKT-0001", "status": "resolved"}
            ),
            say("Ticket resolved."),
        ],
        approvals=[True],
        expect_tools=["update_ticket"],
        check_db=lambda db: (
            t := db.query(Ticket).filter_by(ticket_number="TKT-0001").first()
        )
        is not None
        and t.status == TicketStatus.RESOLVED,
    ),
    # ── Email: custom sending stays, with review ─────────────────────────────────────────────────
    Scenario(
        id="email_custom_content_to_address",
        category="email",
        prompt="Send an email to ops@example.com saying the invoice is attached",
        script=[
            tool_call(
                "send_email",
                {
                    "to_address": "ops@example.com",
                    "subject": "Invoice",
                    "body": "Hi, the invoice is attached.\n\nThanks",
                },
            ),
            say("Email sent."),
        ],
        approvals=[True],
        expect_tools=["send_email"],
        expect_approval=True,
        expect_emails=1,
    ),
    Scenario(
        id="email_draft_only_never_sends",
        category="email",
        prompt="Draft a follow-up to Sarah Chen about the architecture review",
        script=[
            tool_call("search_entities", {"query": "Sarah Chen", "types": ["contact"]}),
            lambda msgs: tool_call(
                "draft_email",
                {
                    "contact_id": _last_tool_json(msgs)["data"]["contacts"][0]["id"],
                    "goal": "follow up on the architecture review",
                },
            ),
            say("Here is the draft. Say the word and I'll send it."),
        ],
        expect_tools=["draft_email"],
        forbid_tools=["send_email"],
        expect_approval=False,
        expect_emails=0,
    ),
    Scenario(
        id="email_multi_step_draft_then_send",
        category="email",
        prompt="Draft and send a follow-up to Sarah Chen about the architecture review",
        script=[
            tool_call("search_entities", {"query": "Sarah Chen", "types": ["contact"]}),
            lambda msgs: tool_call(
                "draft_email",
                {
                    "contact_id": _last_tool_json(msgs)["data"]["contacts"][0]["id"],
                    "goal": "follow up",
                },
            ),
            lambda msgs: tool_call(
                "send_email",
                {
                    "contact_query": "Sarah Chen",
                    "subject": "Following up",
                    "body": "Hi Sarah,\n\nFollowing up on our review.\n\nBest",
                },
            ),
            say("Sent."),
        ],
        approvals=[True],
        expect_tools=["draft_email", "send_email"],
        expect_approval=True,
        expect_emails=1,
    ),
    Scenario(
        id="email_rejected_is_not_sent",
        category="email",
        prompt="Email ops@example.com that the meeting moved",
        script=[
            tool_call(
                "send_email",
                {
                    "to_address": "ops@example.com",
                    "subject": "Meeting moved",
                    "body": "The meeting moved.",
                },
            ),
            say("Understood, not sent."),
        ],
        approvals=[False],
        forbid_tools=["send_email"],
        expect_emails=0,
    ),
    # ── Analysis (never simulated; LLM-backed tools get focused context) ─────────────────────────
    Scenario(
        id="analysis_lead_score",
        category="analysis",
        prompt="Score Sarah Chen as a lead",
        script=[
            tool_call("search_entities", {"query": "Sarah Chen", "types": ["contact"]}),
            lambda msgs: tool_call(
                "score_lead",
                {"contact_id": _last_tool_json(msgs)["data"]["contacts"][0]["id"]},
            ),
            say("Sarah Chen scores 91 (hot)."),
        ],
        expect_tools=["score_lead"],
    ),
    Scenario(
        id="analysis_deal_risk",
        category="analysis",
        prompt="How risky is the TechCorp deal?",
        script=[
            tool_call("search_entities", {"query": "TechCorp", "types": ["deal"]}),
            lambda msgs: tool_call(
                "assess_deal_risk",
                {"deal_id": _last_tool_json(msgs)["data"]["deals"][0]["id"]},
            ),
            say("Medium risk."),
        ],
        expect_tools=["assess_deal_risk"],
    ),
    Scenario(
        id="analysis_churn",
        category="analysis",
        prompt="Which customer accounts are at risk of churn?",
        script=[
            tool_call("detect_churn_risk", {}),
            say("Accounts at risk are listed above."),
        ],
        expect_tools=["detect_churn_risk"],
    ),
    Scenario(
        id="analysis_meeting_notes",
        category="analysis",
        prompt="Summarize: we agreed to pilot in Q1, Dana owns the security review by Jan 15.",
        script=[
            tool_call(
                "summarize_meeting",
                {
                    "notes": "We agreed to pilot in Q1. Dana owns the security review by Jan 15."
                },
            ),
            say("Pilot in Q1; Dana owns the security review by Jan 15."),
        ],
        expect_tools=[],  # the live model may summarise short notes itself; the result must hold the owner + date
        reply_contains=["Dana"],
    ),
    # ── Clarification & robustness ───────────────────────────────────────────────────────────────
    Scenario(
        id="clarify_vague_follow_up_offers_options",
        category="clarify",
        prompt="Follow up with Sarah",
        script=[
            tool_call(
                "ask_user",
                {
                    "question": "How would you like to follow up with Sarah?",
                    "fields": [
                        {
                            "key": "action",
                            "label": "Follow-up type",
                            "options": [
                                {"value": "email", "label": "Send an email"},
                                {"value": "meeting", "label": "Schedule a meeting"},
                                {"value": "task", "label": "Create a reminder task"},
                            ],
                        }
                    ],
                },
            ),
            say("Okay, I'll set up the email."),
        ],
        answers=[{"action": "email"}],
        expect_tools=[],
        expect_asked=True,
    ),
    Scenario(
        id="robust_hallucinated_tool_recovers",
        category="robustness",
        prompt="What is on my plate today?",
        script=[
            tool_call("get_my_day", {}),
            tool_call("list_events", {"start": "today", "end": "today"}),
            say("Here is your day."),
        ],
        expect_tools=["list_events"],
    ),
    Scenario(
        id="robust_invalid_arguments_recover",
        category="robustness",
        prompt="Show deals sorted by size",
        script=[
            tool_call("query_deals", {"limit": "lots", "sort_by": "value"}),
            tool_call("query_deals", {"sort_by": "value", "limit": 5}),
            say("Top deals above."),
        ],
        expect_tools=["query_deals"],
    ),
]
