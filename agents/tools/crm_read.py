"""
Read-only CRM tools. They run automatically (no approval) and always return compact, capped
results with totals, so the model never receives whole tables.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import datetime, timedelta
from typing import Any, Dict, List, Literal, Optional

from pydantic import BaseModel, Field
from sqlalchemy import func, or_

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
from app.models.ticket import Ticket, TicketCategory, TicketPriority, TicketStatus

from agents.tools.common import (
    activity_row,
    campaign_entity,
    clamp_limit,
    contact_entity,
    contact_row,
    deal_entity,
    deal_row,
    dedupe_entities,
    enum_val,
    event_entity,
    event_row,
    full_name,
    iso,
    money,
    parse_dt,
    parse_enum,
    parse_enum_list,
    score_match,
    tokens,
    ticket_entity,
    ticket_row,
)
from agents.tools.registry import ToolContext, ToolResult, agent_tool

OPEN_TICKET_STATES = (
    TicketStatus.OPEN,
    TicketStatus.IN_PROGRESS,
    TicketStatus.PENDING_CUSTOMER,
)

# =================================================================================================
# search_entities
# =================================================================================================


class SearchEntitiesArgs(BaseModel):
    query: str = Field(
        description="Name, email, company, title or ticket number to look up."
    )
    types: Optional[List[Literal["contact", "deal", "ticket", "campaign", "event"]]] = (
        Field(
            default=None,
            description="Restrict to these record types. Default: contacts, deals, tickets.",
        )
    )
    limit: int = Field(default=5, description="Max candidates per type (<=15).")


def _like_filter(columns: List[Any], query: str):
    toks = tokens(query) or [query.lower()]
    clauses = []
    for tok in toks:
        clauses.append(or_(*[c.ilike(f"%{tok}%") for c in columns]))
    return or_(*clauses)


@agent_tool(
    name="search_entities",
    domain="search",
    risk="read",
    args=SearchEntitiesArgs,
    description=(
        "Fuzzy-find CRM records by name/email/company/title. Returns ALL scored candidates (not just the "
        "first). Always use this to obtain ids before reading or changing a specific record. If several "
        "candidates are plausible, ask the user which one with ask_user."
    ),
    summary="Find contacts, deals, tickets, campaigns or events by name",
)
def search_entities(ctx: ToolContext, args: SearchEntitiesArgs) -> ToolResult:
    types = args.types or ["contact", "deal", "ticket"]
    per_type = max(1, min(args.limit, 15))
    q = args.query.strip()
    results: Dict[str, List[Dict[str, Any]]] = {}
    entities = []

    if "contact" in types:
        cols = [Contact.first_name, Contact.last_name, Contact.email, Contact.company]
        rows = ctx.db.query(Contact).filter(_like_filter(cols, q)).limit(200).all()
        scored = sorted(
            (
                (
                    score_match(q, full_name(c), c.email, c.company),
                    c,
                )
                for c in rows
            ),
            key=lambda x: -x[0],
        )
        results["contacts"] = [
            {**contact_row(c), "score": s} for s, c in scored if s > 0.3
        ][:per_type]
        entities += [contact_entity(c) for s, c in scored if s > 0.3][:per_type]

    if "deal" in types:
        rows = (
            ctx.db.query(Deal)
            .filter(_like_filter([Deal.title, Deal.company], q))
            .limit(200)
            .all()
        )
        scored = sorted(
            ((score_match(q, d.title, d.company), d) for d in rows), key=lambda x: -x[0]
        )
        results["deals"] = [{**deal_row(d), "score": s} for s, d in scored if s > 0.3][
            :per_type
        ]
        entities += [deal_entity(d) for s, d in scored if s > 0.3][:per_type]

    if "ticket" in types:
        cols = [
            Ticket.title,
            Ticket.ticket_number,
            Ticket.reporter_name,
            Ticket.reporter_email,
        ]
        rows = ctx.db.query(Ticket).filter(_like_filter(cols, q)).limit(200).all()
        scored = sorted(
            (
                (score_match(q, t.title, t.ticket_number, t.reporter_name), t)
                for t in rows
            ),
            key=lambda x: -x[0],
        )
        results["tickets"] = [
            {**ticket_row(t), "score": s} for s, t in scored if s > 0.3
        ][:per_type]
        entities += [ticket_entity(t) for s, t in scored if s > 0.3][:per_type]

    if "campaign" in types:
        rows = (
            ctx.db.query(Campaign)
            .filter(_like_filter([Campaign.name], q))
            .limit(100)
            .all()
        )
        scored = sorted(
            ((score_match(q, c.name), c) for c in rows), key=lambda x: -x[0]
        )
        results["campaigns"] = [
            {"id": c.id, "name": c.name, "status": enum_val(c.status), "score": s}
            for s, c in scored
            if s > 0.3
        ][:per_type]
        entities += [campaign_entity(c) for s, c in scored if s > 0.3][:per_type]

    if "event" in types:
        rows = (
            ctx.db.query(CalendarEvent)
            .filter(_like_filter([CalendarEvent.title], q))
            .limit(100)
            .all()
        )
        scored = sorted(
            ((score_match(q, e.title), e) for e in rows), key=lambda x: -x[0]
        )
        results["events"] = [
            {**event_row(e), "score": s} for s, e in scored if s > 0.3
        ][:per_type]
        entities += [event_entity(e) for s, e in scored if s > 0.3][:per_type]

    total = sum(len(v) for v in results.values())
    return ToolResult(
        data={"query": q, "total_candidates": total, **results},
        summary=f"{total} candidate(s) for '{q}'",
        entities=dedupe_entities(entities),
    )


# =================================================================================================
# Deals
# =================================================================================================


class QueryDealsArgs(BaseModel):
    stages: Optional[List[str]] = Field(
        default=None,
        description="Any of: prospecting, qualification, proposal, negotiation, closed_won, closed_lost.",
    )
    min_value: Optional[float] = Field(
        default=None, description="Minimum deal value in USD."
    )
    max_value: Optional[float] = Field(
        default=None, description="Maximum deal value in USD."
    )
    company: Optional[str] = Field(
        default=None, description="Company name (partial match)."
    )
    owner: Optional[str] = Field(
        default=None, description="Deal owner name (partial match)."
    )
    priority: Optional[str] = Field(
        default=None, description="low|medium|high|critical"
    )
    text: Optional[str] = Field(
        default=None, description="Free-text match on title/description."
    )
    closing_after: Optional[str] = Field(
        default=None, description="Expected close date >= (ISO date)."
    )
    closing_before: Optional[str] = Field(
        default=None, description="Expected close date <= (ISO date)."
    )
    open_only: bool = Field(
        default=False, description="Exclude closed_won/closed_lost deals."
    )
    sort_by: Literal["value", "close_date", "probability", "created"] = "value"
    order: Literal["desc", "asc"] = "desc"
    limit: int = Field(default=10, description="Rows to return (max 50).")


@agent_tool(
    name="query_deals",
    domain="deals",
    risk="read",
    args=QueryDealsArgs,
    description=(
        "Filter and rank deals in the pipeline. Returns the matching rows (capped) plus the TOTAL count and "
        "TOTAL value of all matches. Use sort_by/order/limit for 'top N', 'biggest', 'soonest closing'."
    ),
    summary="Filter, sort and rank pipeline deals",
)
def query_deals(ctx: ToolContext, args: QueryDealsArgs) -> ToolResult:
    q = ctx.db.query(Deal)
    stages = parse_enum_list(DealStage, args.stages)
    if args.stages and not stages:
        return ToolResult.fail(
            f"Unknown stage(s) {args.stages}. Valid: {[s.value for s in DealStage]}"
        )
    if stages:
        q = q.filter(Deal.stage.in_(stages))
    if args.open_only:
        q = q.filter(Deal.stage.notin_([DealStage.CLOSED_WON, DealStage.CLOSED_LOST]))
    if args.min_value is not None:
        q = q.filter(Deal.value >= args.min_value)
    if args.max_value is not None:
        q = q.filter(Deal.value <= args.max_value)
    if args.company:
        q = q.filter(Deal.company.ilike(f"%{args.company}%"))
    if args.owner:
        q = q.filter(Deal.owner.ilike(f"%{args.owner}%"))
    pr = parse_enum(Priority, args.priority)
    if pr:
        q = q.filter(Deal.priority == pr)
    if args.text:
        q = q.filter(
            or_(
                Deal.title.ilike(f"%{args.text}%"),
                Deal.description.ilike(f"%{args.text}%"),
            )
        )
    after = parse_dt(args.closing_after)
    before = parse_dt(args.closing_before, end_of_day=True)
    if after:
        q = q.filter(Deal.expected_close_date >= after)
    if before:
        q = q.filter(Deal.expected_close_date <= before)

    total = q.count()
    total_value = (
        q.with_entities(func.coalesce(func.sum(Deal.value), 0.0)).scalar() or 0.0
    )
    sort_col = {
        "value": Deal.value,
        "close_date": Deal.expected_close_date,
        "probability": Deal.probability,
        "created": Deal.created_at,
    }[args.sort_by]
    q = q.order_by(sort_col.desc() if args.order == "desc" else sort_col.asc())
    rows = q.limit(clamp_limit(args.limit)).all()
    return ToolResult(
        data={
            "total_matches": total,
            "total_value": total_value,
            "returned": len(rows),
            "deals": [deal_row(d) for d in rows],
        },
        summary=f"{total} deal(s) worth {money(total_value)}",
        entities=[deal_entity(d) for d in rows],
    )


class GetDealArgs(BaseModel):
    deal_id: int


@agent_tool(
    name="get_deal",
    domain="deals",
    risk="read",
    args=GetDealArgs,
    description="Full detail for one deal: fields, linked contacts, recent activities, upcoming meetings.",
    summary="Detail view of a single deal",
)
def get_deal(ctx: ToolContext, args: GetDealArgs) -> ToolResult:
    d = ctx.db.query(Deal).filter(Deal.id == args.deal_id).first()
    if not d:
        return ToolResult.fail(f"Deal #{args.deal_id} not found.")
    acts = (
        ctx.db.query(Activity)
        .filter(Activity.deal_id == d.id)
        .order_by(Activity.created_at.desc())
        .limit(5)
        .all()
    )
    events = (
        ctx.db.query(CalendarEvent)
        .filter(
            CalendarEvent.deal_id == d.id, CalendarEvent.start_time >= datetime.now()
        )
        .order_by(CalendarEvent.start_time)
        .limit(3)
        .all()
    )
    data = {
        **deal_row(d),
        "description": d.description,
        "ai_win_probability": d.ai_win_probability,
        "tags": d.tags or [],
        "contacts": [contact_row(c) for c in d.contacts[:5]],
        "recent_activities": [activity_row(a) for a in acts],
        "upcoming_events": [event_row(e) for e in events],
    }
    return ToolResult(
        data=data,
        summary=f"{d.title} ({d.company}) - {enum_val(d.stage)}, {money(d.value)}",
        entities=[deal_entity(d)] + [contact_entity(c) for c in d.contacts[:5]],
    )


class PipelineSummaryArgs(BaseModel):
    group_by: Literal["stage", "owner", "company", "month"] = "stage"
    open_only: bool = Field(default=False, description="Exclude closed deals.")


@agent_tool(
    name="pipeline_summary",
    domain="deals",
    risk="read",
    args=PipelineSummaryArgs,
    description=(
        "Aggregate pipeline: deal count and total/average value grouped by stage, owner, company or expected "
        "close month. Use for 'how is the pipeline', forecasts and breakdowns."
    ),
    summary="Pipeline totals grouped by stage/owner/company/month",
)
def pipeline_summary(ctx: ToolContext, args: PipelineSummaryArgs) -> ToolResult:
    q = ctx.db.query(Deal)
    if args.open_only:
        q = q.filter(Deal.stage.notin_([DealStage.CLOSED_WON, DealStage.CLOSED_LOST]))
    groups: Dict[str, Dict[str, float]] = defaultdict(
        lambda: {"count": 0, "value": 0.0, "weighted": 0.0}
    )
    total_count, total_value, weighted = 0, 0.0, 0.0
    for d in q.all():
        if args.group_by == "stage":
            key = enum_val(d.stage)
        elif args.group_by == "owner":
            key = d.owner or "unassigned"
        elif args.group_by == "company":
            key = d.company or "unknown"
        else:
            key = (
                d.expected_close_date.strftime("%Y-%m")
                if d.expected_close_date
                else "no close date"
            )
        g = groups[key]
        g["count"] += 1
        g["value"] += d.value or 0
        g["weighted"] += (d.value or 0) * (d.probability or 0) / 100.0
        total_count += 1
        total_value += d.value or 0
        weighted += (d.value or 0) * (d.probability or 0) / 100.0
    rows = [
        {
            "group": k,
            "deals": int(v["count"]),
            "total_value": v["value"],
            "avg_value": round(v["value"] / v["count"], 2),
            "weighted_value": round(v["weighted"], 2),
        }
        for k, v in groups.items()
    ]
    rows.sort(key=lambda r: -r["total_value"])
    return ToolResult(
        data={
            "group_by": args.group_by,
            "total_deals": total_count,
            "total_value": total_value,
            "weighted_forecast": round(weighted, 2),
            "groups": rows[:30],
        },
        summary=f"{total_count} deals, {money(total_value)} total, {money(weighted)} weighted",
    )


# =================================================================================================
# Contacts
# =================================================================================================


class QueryContactsArgs(BaseModel):
    text: Optional[str] = Field(
        default=None, description="Match on name, email or company."
    )
    company: Optional[str] = None
    industry: Optional[str] = None
    lead_status: Optional[str] = Field(
        default=None, description="new|contacted|qualified|unqualified|converted"
    )
    min_lead_score: Optional[int] = Field(
        default=None, description="Minimum lead score 0-100."
    )
    not_contacted_days: Optional[int] = Field(
        default=None,
        description="Only contacts not contacted in at least this many days.",
    )
    sort_by: Literal["lead_score", "created", "last_contacted", "name"] = "lead_score"
    order: Literal["desc", "asc"] = "desc"
    limit: int = 10


@agent_tool(
    name="query_contacts",
    domain="contacts",
    risk="read",
    args=QueryContactsArgs,
    description="Filter and rank contacts/leads (by score, status, company, staleness). Returns capped rows + total.",
    summary="Filter and rank contacts and leads",
)
def query_contacts(ctx: ToolContext, args: QueryContactsArgs) -> ToolResult:
    q = ctx.db.query(Contact)
    if args.text:
        q = q.filter(
            _like_filter(
                [Contact.first_name, Contact.last_name, Contact.email, Contact.company],
                args.text,
            )
        )
    if args.company:
        q = q.filter(Contact.company.ilike(f"%{args.company}%"))
    if args.industry:
        q = q.filter(Contact.industry.ilike(f"%{args.industry}%"))
    status = parse_enum(LeadStatus, args.lead_status)
    if args.lead_status and not status:
        return ToolResult.fail(
            f"Unknown lead_status. Valid: {[s.value for s in LeadStatus]}"
        )
    if status:
        q = q.filter(Contact.lead_status == status)
    if args.min_lead_score is not None:
        q = q.filter(Contact.lead_score >= args.min_lead_score)
    if args.not_contacted_days:
        cutoff = datetime.now() - timedelta(days=args.not_contacted_days)
        q = q.filter(
            or_(Contact.last_contacted.is_(None), Contact.last_contacted <= cutoff)
        )
    total = q.count()
    col = {
        "lead_score": Contact.lead_score,
        "created": Contact.created_at,
        "last_contacted": Contact.last_contacted,
        "name": Contact.last_name,
    }[args.sort_by]
    q = q.order_by(col.desc() if args.order == "desc" else col.asc())
    rows = q.limit(clamp_limit(args.limit)).all()
    return ToolResult(
        data={
            "total_matches": total,
            "returned": len(rows),
            "contacts": [contact_row(c) for c in rows],
        },
        summary=f"{total} contact(s) matched",
        entities=[contact_entity(c) for c in rows],
    )


class GetContactArgs(BaseModel):
    contact_id: int


@agent_tool(
    name="get_contact",
    domain="contacts",
    risk="read",
    args=GetContactArgs,
    description="Full detail for one contact: profile, linked deals, recent activities, open tickets, upcoming meetings.",
    summary="Detail view of a single contact",
)
def get_contact(ctx: ToolContext, args: GetContactArgs) -> ToolResult:
    c = ctx.db.query(Contact).filter(Contact.id == args.contact_id).first()
    if not c:
        return ToolResult.fail(f"Contact #{args.contact_id} not found.")
    acts = (
        ctx.db.query(Activity)
        .filter(Activity.contact_id == c.id)
        .order_by(Activity.created_at.desc())
        .limit(5)
        .all()
    )
    events = (
        ctx.db.query(CalendarEvent)
        .filter(
            CalendarEvent.contact_id == c.id, CalendarEvent.start_time >= datetime.now()
        )
        .order_by(CalendarEvent.start_time)
        .limit(3)
        .all()
    )
    tickets = (
        ctx.db.query(Ticket)
        .filter(Ticket.contact_id == c.id, Ticket.status.in_(OPEN_TICKET_STATES))
        .limit(5)
        .all()
    )
    data = {
        **contact_row(c),
        "phone": c.phone,
        "industry": c.industry,
        "source": c.source,
        "notes": (c.notes or "")[:500],
        "tags": c.tags or [],
        "deals": [deal_row(d) for d in c.deals[:5]],
        "recent_activities": [activity_row(a) for a in acts],
        "upcoming_events": [event_row(e) for e in events],
        "open_tickets": [ticket_row(t) for t in tickets],
    }
    return ToolResult(
        data=data,
        summary=f"{full_name(c)} - {c.job_title or 'contact'} at {c.company or 'n/a'}",
        entities=[contact_entity(c)] + [deal_entity(d) for d in c.deals[:5]],
    )


# =================================================================================================
# Calendar
# =================================================================================================


class ListEventsArgs(BaseModel):
    start: Optional[str] = Field(
        default=None,
        description="Window start (ISO date/time or 'today'). Default: today.",
    )
    end: Optional[str] = Field(
        default=None, description="Window end. Default: 14 days after start."
    )
    contact_id: Optional[int] = None
    deal_id: Optional[int] = None
    text: Optional[str] = Field(default=None, description="Match on title.")
    limit: int = 20


@agent_tool(
    name="list_events",
    domain="calendar",
    risk="read",
    args=ListEventsArgs,
    description="List calendar events in a date window (default: the next 14 days), soonest first.",
    summary="List meetings in a date range",
)
def list_events(ctx: ToolContext, args: ListEventsArgs) -> ToolResult:
    start = parse_dt(args.start) or datetime.now().replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    end = parse_dt(args.end, end_of_day=True) or (start + timedelta(days=14))
    q = ctx.db.query(CalendarEvent).filter(
        CalendarEvent.start_time >= start, CalendarEvent.start_time <= end
    )
    if args.contact_id:
        q = q.filter(CalendarEvent.contact_id == args.contact_id)
    if args.deal_id:
        q = q.filter(CalendarEvent.deal_id == args.deal_id)
    if args.text:
        q = q.filter(CalendarEvent.title.ilike(f"%{args.text}%"))
    total = q.count()
    rows = q.order_by(CalendarEvent.start_time).limit(clamp_limit(args.limit)).all()
    return ToolResult(
        data={
            "window": {"start": iso(start), "end": iso(end)},
            "total_matches": total,
            "events": [event_row(e) for e in rows],
        },
        summary=f"{total} event(s) between {start:%b %d} and {end:%b %d}",
        entities=[event_entity(e) for e in rows],
    )


# =================================================================================================
# Service tickets
# =================================================================================================


class QueryTicketsArgs(BaseModel):
    statuses: Optional[List[str]] = Field(
        default=None, description="open|in_progress|pending_customer|resolved|closed"
    )
    priority: Optional[str] = Field(
        default=None, description="low|medium|high|critical"
    )
    category: Optional[str] = Field(
        default=None,
        description="bug|billing|feature_request|technical|general|onboarding",
    )
    sla_breached: Optional[bool] = Field(
        default=None, description="True: only open tickets past their SLA due time."
    )
    contact_id: Optional[int] = None
    deal_id: Optional[int] = None
    assigned_to: Optional[str] = None
    text: Optional[str] = Field(
        default=None, description="Match on title/reporter/ticket number."
    )
    limit: int = 10


@agent_tool(
    name="query_tickets",
    domain="service",
    risk="read",
    args=QueryTicketsArgs,
    description="Filter service tickets by status, priority, category, SLA breach, contact, deal or assignee.",
    summary="Filter support tickets and SLA status",
)
def query_tickets(ctx: ToolContext, args: QueryTicketsArgs) -> ToolResult:
    q = ctx.db.query(Ticket)
    statuses = parse_enum_list(TicketStatus, args.statuses)
    if args.statuses and not statuses:
        return ToolResult.fail(
            f"Unknown status. Valid: {[s.value for s in TicketStatus]}"
        )
    if statuses:
        q = q.filter(Ticket.status.in_(statuses))
    pr = parse_enum(TicketPriority, args.priority)
    if pr:
        q = q.filter(Ticket.priority == pr)
    cat = parse_enum(TicketCategory, args.category)
    if cat:
        q = q.filter(Ticket.category == cat)
    if args.sla_breached:
        q = q.filter(
            Ticket.status.in_(OPEN_TICKET_STATES), Ticket.sla_due_at < datetime.now()
        )
    if args.contact_id:
        q = q.filter(Ticket.contact_id == args.contact_id)
    if args.deal_id:
        q = q.filter(Ticket.deal_id == args.deal_id)
    if args.assigned_to:
        q = q.filter(Ticket.assigned_to.ilike(f"%{args.assigned_to}%"))
    if args.text:
        q = q.filter(
            _like_filter(
                [Ticket.title, Ticket.reporter_name, Ticket.ticket_number], args.text
            )
        )
    total = q.count()
    rows = q.order_by(Ticket.created_at.desc()).limit(clamp_limit(args.limit)).all()
    return ToolResult(
        data={
            "total_matches": total,
            "returned": len(rows),
            "tickets": [ticket_row(t) for t in rows],
        },
        summary=f"{total} ticket(s) matched",
        entities=[ticket_entity(t) for t in rows],
    )


class GetTicketArgs(BaseModel):
    ticket_id: int


@agent_tool(
    name="get_ticket",
    domain="service",
    risk="read",
    args=GetTicketArgs,
    description="Full detail for one ticket including its message thread.",
    summary="Detail view of a ticket and its messages",
)
def get_ticket(ctx: ToolContext, args: GetTicketArgs) -> ToolResult:
    t = ctx.db.query(Ticket).filter(Ticket.id == args.ticket_id).first()
    if not t:
        return ToolResult.fail(f"Ticket #{args.ticket_id} not found.")
    msgs = [
        {
            "author": m.author_name,
            "internal": bool(m.is_internal),
            "when": iso(m.created_at),
            "body": (m.body or "")[:400],
        }
        for m in t.messages[-8:]
    ]
    return ToolResult(
        data={
            **ticket_row(t),
            "description": (t.description or "")[:800],
            "sentiment": t.sentiment,
            "messages": msgs,
        },
        summary=f"{t.ticket_number}: {t.title} [{enum_val(t.status)}]",
        entities=[ticket_entity(t)],
    )


# =================================================================================================
# Activity timeline & tasks
# =================================================================================================


class GetTimelineArgs(BaseModel):
    entity_type: Literal["contact", "deal"]
    entity_id: int
    since_days: Optional[int] = Field(
        default=None, description="Only activities in the last N days."
    )
    activity_types: Optional[List[str]] = Field(
        default=None, description="call|email|meeting|note|task"
    )
    limit: int = 15


@agent_tool(
    name="get_timeline",
    domain="activity",
    risk="read",
    args=GetTimelineArgs,
    description="Chronological activity history (calls, emails, meetings, notes) for a contact or a deal. Use it for 'what happened with X', 'recent interactions', 'history' or 'what did I do with X' questions.",
    summary="Activity history for a contact or deal",
)
def get_timeline(ctx: ToolContext, args: GetTimelineArgs) -> ToolResult:
    q = ctx.db.query(Activity)
    q = (
        q.filter(Activity.contact_id == args.entity_id)
        if args.entity_type == "contact"
        else q.filter(Activity.deal_id == args.entity_id)
    )
    if args.since_days:
        q = q.filter(
            Activity.created_at >= datetime.now() - timedelta(days=args.since_days)
        )
    types = parse_enum_list(ActivityType, args.activity_types)
    if types:
        q = q.filter(Activity.type.in_(types))
    total = q.count()
    rows = q.order_by(Activity.created_at.desc()).limit(clamp_limit(args.limit)).all()
    return ToolResult(
        data={"total_matches": total, "activities": [activity_row(a) for a in rows]},
        summary=f"{total} activit{'y' if total == 1 else 'ies'} on {args.entity_type} #{args.entity_id}",
    )


class QueryTasksArgs(BaseModel):
    statuses: Optional[List[str]] = Field(
        default=None, description="todo|in_progress|completed|cancelled"
    )
    assigned_to: Optional[str] = None
    contact_id: Optional[int] = None
    due_before: Optional[str] = None
    overdue_only: bool = False
    limit: int = 15


@agent_tool(
    name="query_tasks",
    domain="activity",
    risk="read",
    args=QueryTasksArgs,
    description="List to-do tasks, filtered by status, assignee, contact or due date (incl. overdue).",
    summary="List and filter tasks / to-dos",
)
def query_tasks(ctx: ToolContext, args: QueryTasksArgs) -> ToolResult:
    q = ctx.db.query(Task)
    statuses = parse_enum_list(TaskStatus, args.statuses)
    if statuses:
        q = q.filter(Task.status.in_(statuses))
    if args.assigned_to:
        q = q.filter(Task.assigned_to.ilike(f"%{args.assigned_to}%"))
    if args.contact_id:
        q = q.filter(Task.contact_id == args.contact_id)
    before = parse_dt(args.due_before, end_of_day=True)
    if before:
        q = q.filter(Task.due_date <= before)
    if args.overdue_only:
        q = q.filter(
            Task.due_date < datetime.now(),
            Task.status.in_([TaskStatus.TODO, TaskStatus.IN_PROGRESS]),
        )
    total = q.count()
    rows = q.order_by(Task.due_date.asc()).limit(clamp_limit(args.limit)).all()
    return ToolResult(
        data={
            "total_matches": total,
            "tasks": [
                {
                    "id": t.id,
                    "title": t.title,
                    "status": enum_val(t.status),
                    "priority": enum_val(t.priority),
                    "due_date": iso(t.due_date),
                    "assigned_to": t.assigned_to,
                    "contact_id": t.contact_id,
                }
                for t in rows
            ],
        },
        summary=f"{total} task(s) matched",
    )


# =================================================================================================
# Campaigns
# =================================================================================================


class QueryCampaignsArgs(BaseModel):
    status: Optional[str] = Field(
        default=None, description="draft|scheduled|active|paused|completed|cancelled"
    )
    type: Optional[str] = Field(
        default=None, description="email|sms|nurture_sequence|announcement|promotional"
    )
    text: Optional[str] = None
    limit: int = 10


@agent_tool(
    name="query_campaigns",
    domain="campaigns",
    risk="read",
    args=QueryCampaignsArgs,
    description="List marketing campaigns with status and performance metrics.",
    summary="List campaigns and their performance",
)
def query_campaigns(ctx: ToolContext, args: QueryCampaignsArgs) -> ToolResult:
    q = ctx.db.query(Campaign)
    status = parse_enum(CampaignStatus, args.status)
    if status:
        q = q.filter(Campaign.status == status)
    ctype = parse_enum(CampaignType, args.type)
    if ctype:
        q = q.filter(Campaign.type == ctype)
    if args.text:
        q = q.filter(Campaign.name.ilike(f"%{args.text}%"))
    total = q.count()
    rows = q.order_by(Campaign.created_at.desc()).limit(clamp_limit(args.limit)).all()
    return ToolResult(
        data={
            "total_matches": total,
            "campaigns": [
                {
                    "id": c.id,
                    "name": c.name,
                    "type": enum_val(c.type),
                    "status": enum_val(c.status),
                    "recipients": c.recipient_count,
                    "open_rate": c.open_rate,
                    "click_rate": c.click_rate,
                    "scheduled_at": iso(c.scheduled_at),
                }
                for c in rows
            ],
        },
        summary=f"{total} campaign(s) matched",
        entities=[campaign_entity(c) for c in rows],
    )
