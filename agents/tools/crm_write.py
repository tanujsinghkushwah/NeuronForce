"""
Write and external tools. They never run without user approval (the graph's gate node), and they
only ``flush`` on the shared DB session: the gate commits the whole approved batch in one transaction.

Required values are never invented. Missing ones are collected from the user (see resolvers.py).
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, cast

from pydantic import BaseModel, Field

from app.models.activity import Activity, Task
from app.models.calendar import CalendarEvent
from app.models.campaign import Campaign, CampaignStatus, CampaignType
from app.models.contact import Contact
from app.models.deal import Deal
from app.models.enums import (
    ActivityType,
    DealStage,
    LeadStatus,
    Priority,
    TaskStatus,
)
from app.models.ticket import Ticket, TicketMessage, TicketPriority, TicketStatus

from agents.tools.common import (
    campaign_entity,
    contact_entity,
    deal_entity,
    enum_val,
    event_entity,
    full_name,
    iso,
    money,
    parse_dt,
    parse_enum,
    ticket_entity,
)
from agents.tools.registry import ToolContext, ToolResult, agent_tool

STAGE_PROB = {
    DealStage.PROSPECTING: 15,
    DealStage.QUALIFICATION: 30,
    DealStage.PROPOSAL: 60,
    DealStage.NEGOTIATION: 80,
    DealStage.CLOSED_WON: 100,
    DealStage.CLOSED_LOST: 0,
}

# Entity-picker metadata reused by many tools
_CONTACT_FIELD = {
    "kind": "entity",
    "entity": "contact",
    "label": "Contact",
    "hint": "contact_query",
}
_DEAL_FIELD = {
    "kind": "entity",
    "entity": "deal",
    "label": "Deal",
    "hint": "deal_query",
}
_TICKET_FIELD = {
    "kind": "entity",
    "entity": "ticket",
    "label": "Ticket",
    "hint": "ticket_query",
}
_EVENT_FIELD = {
    "kind": "entity",
    "entity": "event",
    "label": "Meeting",
    "hint": "event_query",
}


def _contact(ctx: ToolContext, contact_id: Optional[int]) -> Optional[Contact]:
    return (
        ctx.db.query(Contact).filter(Contact.id == contact_id).first()
        if contact_id
        else None
    )


# =================================================================================================
# Deals
# =================================================================================================


class CreateDealArgs(BaseModel):
    company: Optional[str] = Field(
        default=None, description="Account/company the deal is with."
    )
    value: Optional[float] = Field(default=None, description="Deal value in USD.")
    stage: Optional[str] = Field(
        default=None,
        description="prospecting|qualification|proposal|negotiation|closed_won|closed_lost",
    )
    title: Optional[str] = Field(
        default=None, description="Deal name. Defaults to '<company> Opportunity'."
    )
    probability: Optional[int] = Field(
        default=None, description="0-100. Defaults from stage."
    )
    priority: Optional[str] = Field(
        default=None, description="low|medium|high|critical"
    )
    expected_close_date: Optional[str] = Field(
        default=None, description="ISO date. Defaults to +30 days."
    )
    contact_id: Optional[int] = Field(
        default=None, description="Primary contact to link."
    )
    description: Optional[str] = None


@agent_tool(
    name="create_deal",
    domain="deals",
    risk="write",
    args=CreateDealArgs,
    required=["company", "value", "stage"],
    fields={
        "company": {"kind": "choice", "resolver": "company", "label": "Company"},
        "value": {"kind": "number", "resolver": "deal_value", "label": "Deal value"},
        "stage": {"kind": "choice", "resolver": "deal_stage", "label": "Stage"},
    },
    description=(
        "Create a new deal. Requires company, value and stage; if the user has not stated them, still call this "
        "tool with what is known and leave the rest empty. The system will ask the user for the missing values."
    ),
    summary="Create a deal in the pipeline",
)
def create_deal(ctx: ToolContext, args: CreateDealArgs) -> ToolResult:
    stage = parse_enum(DealStage, args.stage)
    if not stage:
        return ToolResult.fail(
            f"Unknown stage '{args.stage}'. Valid: {[s.value for s in DealStage]}"
        )
    prio = parse_enum(Priority, args.priority) or Priority.MEDIUM
    prob = args.probability if args.probability is not None else STAGE_PROB[stage]
    close = parse_dt(args.expected_close_date) or (datetime.now() + timedelta(days=30))
    title = args.title or f"{args.company} Opportunity"
    deal = Deal(
        title=title,
        company=args.company,
        value=float(args.value or 0),
        stage=stage,
        probability=prob,
        priority=prio,
        expected_close_date=close,
        ai_win_probability=round(prob / 100.0, 2),
        owner=ctx.user_label if ctx.user else None,
        description=args.description or f"Created via AI assistant for {args.company}.",
    )
    contact = _contact(ctx, args.contact_id)
    if contact:
        deal.contacts.append(contact)
    ctx.db.add(deal)
    ctx.db.flush()
    return ToolResult(
        data={"deal": _deal_dict(deal)},
        summary=f"Created deal '{deal.title}' ({deal.company}, {money(cast(float, deal.value))}, {stage.value}).",
        entities=[deal_entity(deal)] + ([contact_entity(contact)] if contact else []),
    )


def _deal_dict(d: Deal) -> Dict[str, Any]:
    return {
        "id": d.id,
        "title": d.title,
        "company": d.company,
        "value": d.value,
        "stage": enum_val(d.stage),
        "probability": d.probability,
    }


class UpdateDealArgs(BaseModel):
    deal_id: Optional[int] = Field(
        default=None, description="Deal id (get it via search_entities / query_deals)."
    )
    deal_query: Optional[str] = Field(
        default=None, description="Deal name/company text if the id is unknown."
    )
    stage: Optional[str] = None
    value: Optional[float] = None
    probability: Optional[int] = None
    priority: Optional[str] = None
    expected_close_date: Optional[str] = None
    owner: Optional[str] = None
    description: Optional[str] = None


@agent_tool(
    name="update_deal",
    domain="deals",
    risk="write",
    args=UpdateDealArgs,
    required=["deal_id"],
    fields={"deal_id": _DEAL_FIELD},
    description="Update fields of ONE existing deal (stage, value, probability, priority, close date, owner).",
    summary="Update a deal",
)
def update_deal(ctx: ToolContext, args: UpdateDealArgs) -> ToolResult:
    d = ctx.db.query(Deal).filter(Deal.id == args.deal_id).first()
    if not d:
        return ToolResult.fail(f"Deal #{args.deal_id} not found.")
    changes: List[str] = []
    if args.stage is not None:
        st = parse_enum(DealStage, args.stage)
        if not st:
            return ToolResult.fail(f"Unknown stage '{args.stage}'.")
        d.stage = st
        if args.probability is None:
            d.probability = STAGE_PROB[st]
            d.ai_win_probability = round(STAGE_PROB[st] / 100.0, 2)
        if st in (DealStage.CLOSED_WON, DealStage.CLOSED_LOST):
            d.actual_close_date = datetime.now()
        changes.append(f"stage → {st.value}")
    if args.value is not None:
        d.value = float(args.value)
        changes.append(f"value → {money(args.value)}")
    if args.probability is not None:
        d.probability = int(args.probability)
        d.ai_win_probability = round(int(args.probability) / 100.0, 2)
        changes.append(f"probability → {args.probability}%")
    if args.priority is not None:
        pr = parse_enum(Priority, args.priority)
        if pr:
            d.priority = pr
            changes.append(f"priority → {pr.value}")
    if args.expected_close_date is not None:
        dt = parse_dt(args.expected_close_date)
        if dt:
            d.expected_close_date = dt
            changes.append(f"close date → {dt:%Y-%m-%d}")
    if args.owner is not None:
        d.owner = args.owner
        changes.append(f"owner → {args.owner}")
    if args.description is not None:
        d.description = args.description
        changes.append("description updated")
    if not changes:
        return ToolResult.fail("No changes were specified for the deal.")
    ctx.db.flush()
    return ToolResult(
        data={"deal": _deal_dict(d), "changes": changes},
        summary=f"Updated '{d.title}': " + ", ".join(changes) + ".",
        entities=[deal_entity(d)],
    )


# =================================================================================================
# Contacts
# =================================================================================================


class CreateContactArgs(BaseModel):
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    email: Optional[str] = None
    company: Optional[str] = None
    job_title: Optional[str] = None
    phone: Optional[str] = None
    industry: Optional[str] = None
    source: Optional[str] = None
    notes: Optional[str] = None


@agent_tool(
    name="create_contact",
    domain="contacts",
    risk="write",
    args=CreateContactArgs,
    required=["first_name", "last_name", "email"],
    fields={
        "first_name": {"kind": "text", "label": "First name"},
        "last_name": {"kind": "text", "label": "Last name"},
        "email": {"kind": "text", "label": "Email", "placeholder": "name@company.com"},
    },
    description="Create a new contact/lead. Requires first name, last name and email - never invent them.",
    summary="Create a contact",
)
def create_contact(ctx: ToolContext, args: CreateContactArgs) -> ToolResult:
    existing = ctx.db.query(Contact).filter(Contact.email == args.email).first()
    if existing:
        return ToolResult(
            data={"contact_id": existing.id, "already_existed": True},
            summary=f"{full_name(existing)} already exists with email {args.email}; no duplicate created.",
            entities=[contact_entity(existing)],
        )
    c = Contact(
        first_name=args.first_name,
        last_name=args.last_name,
        email=args.email,
        company=args.company,
        job_title=args.job_title,
        phone=args.phone,
        industry=args.industry,
        source=args.source or "AI Assistant",
        notes=args.notes,
        lead_status=LeadStatus.NEW,
    )
    ctx.db.add(c)
    ctx.db.flush()
    return ToolResult(
        data={"contact_id": c.id, "name": full_name(c), "email": c.email},
        summary=f"Created contact {full_name(c)} ({c.email}).",
        entities=[contact_entity(c)],
    )


class UpdateContactArgs(BaseModel):
    contact_id: Optional[int] = None
    contact_query: Optional[str] = Field(
        default=None, description="Name/email text if the id is unknown."
    )
    first_name: Optional[str] = None
    last_name: Optional[str] = None
    email: Optional[str] = None
    phone: Optional[str] = None
    company: Optional[str] = None
    job_title: Optional[str] = None
    lead_status: Optional[str] = Field(
        default=None, description="new|contacted|qualified|unqualified|converted"
    )
    lead_score: Optional[int] = None
    notes: Optional[str] = None


@agent_tool(
    name="update_contact",
    domain="contacts",
    risk="write",
    args=UpdateContactArgs,
    required=["contact_id"],
    fields={"contact_id": _CONTACT_FIELD},
    description="Update fields on ONE existing contact.",
    summary="Update a contact",
)
def update_contact(ctx: ToolContext, args: UpdateContactArgs) -> ToolResult:
    c = _contact(ctx, args.contact_id)
    if not c:
        return ToolResult.fail(f"Contact #{args.contact_id} not found.")
    changes: List[str] = []
    for attr in (
        "first_name",
        "last_name",
        "email",
        "phone",
        "company",
        "job_title",
        "notes",
    ):
        val = getattr(args, attr)
        if val is not None:
            setattr(c, attr, val)
            changes.append(
                f"{attr.replace('_', ' ')} → {val if attr != 'notes' else '(updated)'}"
            )
    if args.lead_status is not None:
        ls = parse_enum(LeadStatus, args.lead_status)
        if not ls:
            return ToolResult.fail(f"Unknown lead status '{args.lead_status}'.")
        c.lead_status = ls
        changes.append(f"lead status → {ls.value}")
    if args.lead_score is not None:
        c.lead_score = int(args.lead_score)
        changes.append(f"lead score → {args.lead_score}")
    if not changes:
        return ToolResult.fail("No changes were specified for the contact.")
    ctx.db.flush()
    return ToolResult(
        data={"contact_id": c.id, "changes": changes},
        summary=f"Updated {full_name(c)}: " + ", ".join(changes) + ".",
        entities=[contact_entity(c)],
    )


# =================================================================================================
# Calendar
# =================================================================================================


class ScheduleMeetingArgs(BaseModel):
    start: Optional[str] = Field(
        default=None, description="Start as ISO datetime (e.g. 2026-12-10T14:00)."
    )
    end: Optional[str] = Field(
        default=None, description="End ISO datetime. Default: start + duration."
    )
    duration_minutes: Optional[int] = Field(default=None, description="Default 45.")
    title: Optional[str] = Field(
        default=None, description="Defaults to 'Meeting with <contact>'."
    )
    contact_id: Optional[int] = None
    contact_query: Optional[str] = Field(
        default=None, description="Contact name text if the id is unknown."
    )
    deal_id: Optional[int] = None
    attendees: Optional[List[str]] = Field(
        default=None, description="Extra attendee emails."
    )
    location: Optional[str] = None
    description: Optional[str] = None


@agent_tool(
    name="schedule_meeting",
    domain="calendar",
    risk="write",
    args=ScheduleMeetingArgs,
    required=["start", "contact_id"],
    satisfied_by={"contact_id": ["attendees"]},
    fields={
        "start": {"kind": "datetime", "resolver": "datetime_slots", "label": "When"},
        "contact_id": {**_CONTACT_FIELD, "label": "With"},
    },
    description=(
        "Schedule a meeting. Needs a start time and a contact (or attendee emails). If unknown, call with what "
        "is known: the system will offer free calendar slots and matching contacts to the user."
    ),
    summary="Schedule a meeting",
)
def schedule_meeting(ctx: ToolContext, args: ScheduleMeetingArgs) -> ToolResult:
    start = parse_dt(args.start)
    if not start:
        return ToolResult.fail(f"Could not understand the start time '{args.start}'.")
    duration = args.duration_minutes or 45
    end = parse_dt(args.end) or (start + timedelta(minutes=duration))
    if end <= start:
        end = start + timedelta(minutes=duration)
    contact = _contact(ctx, args.contact_id)
    attendees = list(args.attendees or [])
    if contact and contact.email and contact.email not in attendees:
        attendees.append(str(contact.email))
    title = args.title or (
        f"Meeting with {full_name(contact)}" if contact else "Meeting"
    )
    ev = CalendarEvent(
        title=title,
        description=args.description or "",
        start_time=start,
        end_time=end,
        location=args.location or "Google Meet / Zoom",
        event_type="client_meeting",
        attendees=attendees,
        color="#6366f1",
        is_all_day=False,
        reminder_minutes=15,
        contact_id=contact.id if contact else None,
        deal_id=args.deal_id,
    )
    ctx.db.add(ev)
    ctx.db.flush()
    return ToolResult(
        data={
            "event": {
                "id": ev.id,
                "title": ev.title,
                "start": iso(start),
                "end": iso(end),
                "attendees": attendees,
            }
        },
        summary=f"Scheduled '{title}' on {start:%a %b %d, %I:%M %p} – {end:%I:%M %p}.",
        entities=[event_entity(ev)] + ([contact_entity(contact)] if contact else []),
    )


class UpdateMeetingArgs(BaseModel):
    event_id: Optional[int] = None
    event_query: Optional[str] = Field(
        default=None, description="Meeting title text if the id is unknown."
    )
    title: Optional[str] = None
    start: Optional[str] = None
    end: Optional[str] = None
    location: Optional[str] = None
    description: Optional[str] = None


@agent_tool(
    name="update_meeting",
    domain="calendar",
    risk="write",
    args=UpdateMeetingArgs,
    required=["event_id"],
    fields={"event_id": _EVENT_FIELD},
    description="Reschedule or edit one calendar event (title, start/end, location).",
    summary="Update or reschedule a meeting",
)
def update_meeting(ctx: ToolContext, args: UpdateMeetingArgs) -> ToolResult:
    ev = ctx.db.query(CalendarEvent).filter(CalendarEvent.id == args.event_id).first()
    if not ev:
        return ToolResult.fail(f"Event #{args.event_id} not found.")
    changes = []
    if args.title:
        ev.title = args.title
        changes.append(f"title → {args.title}")
    if args.start:
        st = parse_dt(args.start)
        if not st:
            return ToolResult.fail(f"Could not understand start time '{args.start}'.")
        length = ev.end_time - ev.start_time
        ev.start_time = st
        ev.end_time = parse_dt(args.end) or (st + length)
        changes.append(f"start → {st:%a %b %d, %I:%M %p}")
    elif args.end:
        en = parse_dt(args.end)
        if en:
            ev.end_time = en
            changes.append(f"end → {en:%I:%M %p}")
    if args.location:
        ev.location = args.location
        changes.append(f"location → {args.location}")
    if args.description:
        ev.description = args.description
        changes.append("description updated")
    if not changes:
        return ToolResult.fail("No changes were specified for the meeting.")
    ctx.db.flush()
    return ToolResult(
        data={"event_id": ev.id, "changes": changes},
        summary=f"Updated '{ev.title}': " + ", ".join(changes) + ".",
        entities=[event_entity(ev)],
    )


class CancelMeetingArgs(BaseModel):
    event_id: Optional[int] = None
    event_query: Optional[str] = None


@agent_tool(
    name="cancel_meeting",
    domain="calendar",
    risk="write",
    args=CancelMeetingArgs,
    required=["event_id"],
    fields={"event_id": _EVENT_FIELD},
    description="Delete one calendar event.",
    summary="Cancel a meeting",
)
def cancel_meeting(ctx: ToolContext, args: CancelMeetingArgs) -> ToolResult:
    ev = ctx.db.query(CalendarEvent).filter(CalendarEvent.id == args.event_id).first()
    if not ev:
        return ToolResult.fail(f"Event #{args.event_id} not found.")
    title, when = ev.title, ev.start_time
    ctx.db.delete(ev)
    ctx.db.flush()
    return ToolResult(
        data={"event_id": args.event_id},
        summary=f"Cancelled '{title}' ({when:%a %b %d, %I:%M %p}).",
    )


# =================================================================================================
# Tasks & activity log
# =================================================================================================


class CreateTaskArgs(BaseModel):
    title: Optional[str] = None
    due_date: Optional[str] = Field(default=None, description="ISO date/time.")
    priority: Optional[str] = Field(
        default=None, description="low|medium|high|critical"
    )
    contact_id: Optional[int] = None
    contact_query: Optional[str] = None
    assigned_to: Optional[str] = None
    description: Optional[str] = None


@agent_tool(
    name="create_task",
    domain="activity",
    risk="write",
    args=CreateTaskArgs,
    required=["title"],
    fields={"title": {"kind": "text", "label": "Task"}},
    description="Create a to-do task (optionally linked to a contact, with a due date).",
    summary="Create a task",
)
def create_task(ctx: ToolContext, args: CreateTaskArgs) -> ToolResult:
    due = parse_dt(args.due_date)
    t = Task(
        title=args.title,
        description=args.description,
        status=TaskStatus.TODO,
        priority=parse_enum(Priority, args.priority) or Priority.MEDIUM,
        due_date=due,
        contact_id=args.contact_id,
        assigned_to=args.assigned_to or (ctx.user_label if ctx.user else None),
    )
    ctx.db.add(t)
    ctx.db.flush()
    return ToolResult(
        data={"task_id": t.id},
        summary=f"Created task '{t.title}'" + (f", due {due:%b %d}." if due else "."),
    )


class LogActivityArgs(BaseModel):
    type: Optional[str] = Field(
        default=None, description="call|email|meeting|note|task"
    )
    subject: Optional[str] = None
    description: Optional[str] = None
    outcome: Optional[str] = None
    contact_id: Optional[int] = None
    contact_query: Optional[str] = None
    deal_id: Optional[int] = None


@agent_tool(
    name="log_activity",
    domain="activity",
    risk="write",
    args=LogActivityArgs,
    required=["type", "subject", "contact_id"],
    satisfied_by={"contact_id": ["deal_id"]},
    fields={
        "type": {"kind": "choice", "resolver": "activity_type", "label": "Type"},
        "subject": {"kind": "text", "label": "Subject"},
        "contact_id": _CONTACT_FIELD,
    },
    description="Log a call, note, email or meeting on a contact's or deal's timeline.",
    summary="Log an activity",
)
def log_activity(ctx: ToolContext, args: LogActivityArgs) -> ToolResult:
    atype = parse_enum(ActivityType, args.type)
    if not atype:
        return ToolResult.fail(f"Unknown activity type '{args.type}'.")
    a = Activity(
        type=atype,
        subject=args.subject,
        description=args.description,
        outcome=args.outcome,
        contact_id=args.contact_id,
        deal_id=args.deal_id,
        completed_at=datetime.now(),
    )
    ctx.db.add(a)
    if args.contact_id:
        c = _contact(ctx, args.contact_id)
        if c:
            c.last_contacted = datetime.now()
    ctx.db.flush()
    return ToolResult(
        data={"activity_id": a.id}, summary=f"Logged {atype.value}: '{a.subject}'."
    )


# =================================================================================================
# Tickets
# =================================================================================================


class UpdateTicketArgs(BaseModel):
    ticket_id: Optional[int] = None
    ticket_query: Optional[str] = Field(
        default=None, description="Ticket number/title text if the id is unknown."
    )
    status: Optional[str] = Field(
        default=None, description="open|in_progress|pending_customer|resolved|closed"
    )
    priority: Optional[str] = Field(
        default=None, description="low|medium|high|critical"
    )
    assigned_to: Optional[str] = None
    internal_notes: Optional[str] = None


@agent_tool(
    name="update_ticket",
    domain="service",
    risk="write",
    args=UpdateTicketArgs,
    required=["ticket_id"],
    fields={"ticket_id": _TICKET_FIELD},
    description="Change status, priority, assignee or internal notes of ONE ticket.",
    summary="Update a ticket",
)
def update_ticket(ctx: ToolContext, args: UpdateTicketArgs) -> ToolResult:
    t = ctx.db.query(Ticket).filter(Ticket.id == args.ticket_id).first()
    if not t:
        return ToolResult.fail(f"Ticket #{args.ticket_id} not found.")
    changes = []
    if args.status:
        st = parse_enum(TicketStatus, args.status)
        if not st:
            return ToolResult.fail(f"Unknown ticket status '{args.status}'.")
        t.status = st
        if st in (TicketStatus.RESOLVED, TicketStatus.CLOSED) and not t.resolved_at:
            t.resolved_at = datetime.now()
        changes.append(f"status → {st.value}")
    if args.priority:
        pr = parse_enum(TicketPriority, args.priority)
        if pr:
            t.priority = pr
            changes.append(f"priority → {pr.value}")
    if args.assigned_to:
        t.assigned_to = args.assigned_to
        changes.append(f"assignee → {args.assigned_to}")
    if args.internal_notes:
        t.internal_notes = args.internal_notes
        changes.append("internal notes updated")
    if not changes:
        return ToolResult.fail("No changes were specified for the ticket.")
    ctx.db.flush()
    return ToolResult(
        data={"ticket_id": t.id, "changes": changes},
        summary=f"Updated {t.ticket_number}: " + ", ".join(changes) + ".",
        entities=[ticket_entity(t)],
    )


class AddTicketReplyArgs(BaseModel):
    ticket_id: Optional[int] = None
    ticket_query: Optional[str] = None
    body: Optional[str] = None
    is_internal: bool = Field(default=False, description="True for an internal note.")


@agent_tool(
    name="add_ticket_reply",
    domain="service",
    risk="write",
    args=AddTicketReplyArgs,
    required=["ticket_id", "body"],
    fields={
        "ticket_id": _TICKET_FIELD,
        "body": {"kind": "text", "label": "Reply text"},
    },
    description="Add a reply or internal note to a ticket's thread.",
    summary="Reply to a ticket",
)
def add_ticket_reply(ctx: ToolContext, args: AddTicketReplyArgs) -> ToolResult:
    t = ctx.db.query(Ticket).filter(Ticket.id == args.ticket_id).first()
    if not t:
        return ToolResult.fail(f"Ticket #{args.ticket_id} not found.")
    ctx.db.add(
        TicketMessage(
            ticket_id=t.id,
            author_name=ctx.user_label,
            author_email=getattr(ctx.user, "email", None),
            body=args.body,
            is_internal=args.is_internal,
            is_ai_generated=True,
        )
    )
    if not t.first_response_at and not args.is_internal:
        t.first_response_at = datetime.now()
    ctx.db.flush()
    return ToolResult(
        data={"ticket_id": t.id},
        summary=f"Added {'internal note' if args.is_internal else 'reply'} to {t.ticket_number}.",
        entities=[ticket_entity(t)],
    )


# =================================================================================================
# Campaigns
# =================================================================================================


class CreateCampaignArgs(BaseModel):
    name: Optional[str] = None
    type: Optional[str] = Field(
        default=None, description="email|sms|nurture_sequence|announcement|promotional"
    )
    subject: Optional[str] = None
    preview_text: Optional[str] = None
    body_text: Optional[str] = None
    target_segment: Optional[str] = None
    channels: Optional[List[str]] = None
    social_copy: Optional[Dict[str, str]] = None
    deal_id: Optional[int] = None


@agent_tool(
    name="create_campaign",
    domain="campaigns",
    risk="write",
    args=CreateCampaignArgs,
    required=["name"],
    fields={"name": {"kind": "text", "label": "Campaign name"}},
    description=(
        "Create a DRAFT campaign. For generated copy, call draft_campaign first and pass its output "
        "(name, subject, body_text, social_copy) here."
    ),
    summary="Create a marketing campaign draft",
)
def create_campaign(ctx: ToolContext, args: CreateCampaignArgs) -> ToolResult:
    ctype = parse_enum(CampaignType, args.type) or CampaignType.PROMOTIONAL
    segment = args.target_segment or "all_contacts"
    meta: Dict[str, Any] = {"segment": segment, "channels": args.channels or ["email"]}
    if args.social_copy:
        meta["social_copy"] = args.social_copy
    if args.deal_id:
        meta["deal_id"] = args.deal_id
    body = args.body_text or ""
    camp = Campaign(
        name=args.name,
        type=ctype,
        status=CampaignStatus.DRAFT,
        subject=args.subject,
        preview_text=args.preview_text,
        body_text=body,
        body_html="<p>" + body.replace("\n", "<br/>") + "</p>" if body else None,
        audience_filter=meta,
        description=f"AI-assisted campaign for {segment.replace('_', ' ')}.",
        created_by=ctx.user_label if ctx.user else None,
    )
    ctx.db.add(camp)
    ctx.db.flush()
    return ToolResult(
        data={
            "campaign": {
                "id": camp.id,
                "name": camp.name,
                "status": "draft",
                "subject": camp.subject,
            }
        },
        summary=f"Created draft campaign '{camp.name}'.",
        entities=[campaign_entity(camp)],
    )


# =================================================================================================
# Email (external)
# =================================================================================================


class SendEmailArgs(BaseModel):
    contact_id: Optional[int] = Field(
        default=None, description="Recipient contact (preferred)."
    )
    contact_query: Optional[str] = Field(
        default=None, description="Recipient name text if the id is unknown."
    )
    to_address: Optional[str] = Field(
        default=None, description="Recipient email when not a CRM contact."
    )
    subject: Optional[str] = None
    body: Optional[str] = Field(
        default=None, description="Plain-text email body, including signature."
    )


@agent_tool(
    name="send_email",
    domain="email",
    risk="external",
    args=SendEmailArgs,
    required=["contact_id", "subject", "body"],
    satisfied_by={"contact_id": ["to_address"]},
    fields={
        "contact_id": {**_CONTACT_FIELD, "label": "Recipient"},
        "subject": {"kind": "text", "label": "Subject"},
        "body": {"kind": "text", "label": "Email body"},
    },
    description=(
        "Send a real email via the platform's email service (logged on the contact's timeline). Works with "
        "user-written text or output of draft_email. The user reviews and can edit the email before it is sent."
    ),
    summary="Send an email",
)
def send_email(ctx: ToolContext, args: SendEmailArgs) -> ToolResult:
    from agents.tools.email_tools import send_email_message

    contact = _contact(ctx, args.contact_id)
    to_email = args.to_address or (contact.email if contact else None)
    if not to_email:
        who = full_name(contact) if contact else "the recipient"
        return ToolResult.fail(f"{who} has no email address on file.")
    res = send_email_message(
        to_email=str(to_email),
        subject=args.subject or "",
        body=args.body or "",
        to_name=full_name(contact) if contact else None,
        contact_id=cast(int, contact.id) if contact else None,
    )
    sent_live = bool(res.get("sent_live"))
    status = res.get("delivery_status") or (
        f"Email sent to {to_email}." if sent_live else f"Email logged for {to_email}."
    )
    return ToolResult(
        ok=bool(res.get("success", True)),
        data={**res, "to": to_email, "sent_live": sent_live},
        summary=status,
        entities=[contact_entity(contact)] if contact else [],
        error=res.get("error") if not res.get("success", True) else None,
    )
