"""
Missing-argument resolution.

When a write tool is called without a required value, the server (not the model) builds an
``InputRequest`` whose options come from real CRM data: deal stages, matching contacts with
company/email, free calendar slots, recent companies, etc. Entity hints such as ``contact_query``
are resolved automatically when there is exactly one strong match.
"""

from __future__ import annotations

from datetime import datetime, timedelta
from statistics import median
from typing import Any, Dict, List, Optional, Tuple

from app.models.calendar import CalendarEvent
from app.models.contact import Contact
from app.models.deal import Deal
from app.models.enums import ActivityType, DealStage, LeadStatus, Priority
from app.models.ticket import Ticket, TicketPriority, TicketStatus

from agents.tools.common import enum_val, full_name, money, score_match
from agents.tools.crm_read import SearchEntitiesArgs, search_entities
from agents.tools.registry import (
    InputField,
    InputOption,
    InputRequest,
    ToolContext,
    ToolSpec,
)

STAGE_PROB = {
    "prospecting": 15,
    "qualification": 30,
    "proposal": 60,
    "negotiation": 80,
    "closed_won": 100,
    "closed_lost": 0,
}

ENTITY_TYPES = {
    "contact": "contact",
    "deal": "deal",
    "ticket": "ticket",
    "event": "event",
}


# --- entity candidates -----------------------------------------------------------------------------


def _candidate_options(
    ctx: ToolContext, kind: str, query: Optional[str]
) -> Tuple[List[InputOption], bool]:
    """Return (options, strong_unique). ``strong_unique`` means the first option can be auto-selected."""
    options: List[InputOption] = []
    strong = False
    if query:
        res = search_entities(ctx, SearchEntitiesArgs(query=query, types=[kind], limit=6))  # type: ignore[arg-type]
        rows = (res.data or {}).get(f"{kind}s", [])
        for r in rows:
            options.append(_option_for(kind, r))
        if rows:
            top = rows[0]["score"]
            second = rows[1]["score"] if len(rows) > 1 else 0.0
            strong = (len(rows) == 1 and top >= 0.6) or (top >= 0.9 and second < 0.6)
    if not options:  # nothing matched: offer recent records instead
        options = _recent_options(ctx, kind)
    return options, strong


def _option_for(kind: str, r: Dict[str, Any]) -> InputOption:
    if kind == "contact":
        desc = " · ".join(
            x for x in (r.get("job_title"), r.get("company"), r.get("email")) if x
        )
        return InputOption(value=r["id"], label=r["name"], description=desc)
    if kind == "deal":
        desc = f"{r.get('company') or ''} · {r.get('stage')} · {money(r.get('value'))}"
        return InputOption(value=r["id"], label=r["title"], description=desc)
    if kind == "ticket":
        return InputOption(
            value=r["id"],
            label=f"{r.get('number')}: {r['title']}",
            description=f"{r.get('status')} · {r.get('priority')}",
        )
    return InputOption(
        value=r["id"],
        label=r.get("title") or str(r["id"]),
        description=r.get("start") or "",
    )


def _recent_options(ctx: ToolContext, kind: str, n: int = 5) -> List[InputOption]:
    db = ctx.db
    if kind == "contact":
        rows = db.query(Contact).order_by(Contact.updated_at.desc()).limit(n).all()
        return [
            InputOption(
                value=c.id,
                label=full_name(c),
                description=" · ".join(
                    x for x in (c.job_title, c.company, c.email) if x
                ),
            )
            for c in rows
        ]
    if kind == "deal":
        rows = db.query(Deal).order_by(Deal.updated_at.desc()).limit(n).all()
        return [
            InputOption(
                value=d.id,
                label=d.title,
                description=f"{d.company or ''} · {enum_val(d.stage)} · {money(d.value)}",
            )
            for d in rows
        ]
    if kind == "ticket":
        rows = (
            db.query(Ticket)
            .filter(Ticket.status.in_([TicketStatus.OPEN, TicketStatus.IN_PROGRESS]))
            .order_by(Ticket.created_at.desc())
            .limit(n)
            .all()
        )
        return [
            InputOption(
                value=t.id,
                label=f"{t.ticket_number}: {t.title}",
                description=f"{enum_val(t.status)} · {enum_val(t.priority)}",
            )
            for t in rows
        ]
    rows = (
        db.query(CalendarEvent)
        .filter(CalendarEvent.start_time >= datetime.now())
        .order_by(CalendarEvent.start_time)
        .limit(n)
        .all()
    )
    return [
        InputOption(
            value=e.id,
            label=e.title,
            description=e.start_time.strftime("%a %b %d, %I:%M %p"),
        )
        for e in rows
    ]


# --- free calendar slots ---------------------------------------------------------------------------


def free_slots(
    ctx: ToolContext, duration_min: int = 45, count: int = 3
) -> List[datetime]:
    """Next free business-hour slots (Mon-Fri 9-17), one per day, avoiding existing events."""
    now = datetime.now()
    start_day = now.replace(hour=0, minute=0, second=0, microsecond=0)
    horizon = start_day + timedelta(days=10)
    events = (
        ctx.db.query(CalendarEvent)
        .filter(CalendarEvent.end_time >= now, CalendarEvent.start_time <= horizon)
        .all()
    )
    busy = [(e.start_time, e.end_time) for e in events]
    slots: List[datetime] = []
    day = start_day
    while day < horizon and len(slots) < count:
        if day.weekday() < 5:
            cursor = day.replace(hour=9)
            while cursor.hour < 17:
                end = cursor + timedelta(minutes=duration_min)
                if (
                    cursor > now + timedelta(minutes=30)
                    and end.hour <= 17
                    and not any(
                        cursor < b_end and end > b_start for b_start, b_end in busy
                    )
                ):
                    slots.append(cursor)
                    break
                cursor += timedelta(minutes=30)
        day += timedelta(days=1)
    return slots


# --- per-field resolvers ---------------------------------------------------------------------------


def _field_for(
    spec: ToolSpec, key: str, args: Dict[str, Any], ctx: ToolContext
) -> Tuple[InputField, Optional[Any]]:
    """Build the InputField for a missing ``key``. Second value is an auto-resolved value, if any."""
    meta = spec.fields.get(key, {})
    kind = meta.get("kind", "text")
    label = meta.get("label", key.replace("_", " ").title())
    resolver = meta.get("resolver")

    if kind == "entity":
        etype = meta.get("entity", "contact")
        query = args.get(meta.get("hint", f"{etype}_query"))
        options, strong = _candidate_options(ctx, etype, query)
        if strong and options:
            return InputField(key=key, label=label, kind="entity"), options[0].value
        return (
            InputField(
                key=key,
                label=label,
                kind="entity",
                options=options,
                suggested=options[0].value if options and query else None,
                placeholder=f"Search {etype}s…",
            ),
            None,
        )

    if resolver == "deal_stage":
        return (
            InputField(
                key=key,
                label=label,
                kind="choice",
                options=[
                    InputOption(
                        value=s.value,
                        label=s.value.replace("_", " ").title(),
                        description=f"~{STAGE_PROB[s.value]}% win probability",
                    )
                    for s in DealStage
                    if s not in (DealStage.CLOSED_WON, DealStage.CLOSED_LOST)
                ],
                suggested="prospecting",
            ),
            None,
        )

    if resolver == "deal_value":
        values = [
            r[0]
            for r in ctx.db.query(Deal.value).filter(Deal.value > 0).limit(500).all()
        ]
        med = float(median(values)) if values else 50000.0
        presets = sorted({25000.0, 50000.0, 100000.0, 250000.0, round(med, -3)})
        return (
            InputField(
                key=key,
                label=label,
                kind="number",
                options=[InputOption(value=v, label=money(v)) for v in presets],
                suggested=round(med, -3),
                placeholder="Deal value in USD",
            ),
            None,
        )

    if resolver == "company":
        rows = (
            ctx.db.query(Contact.company)
            .filter(Contact.company.isnot(None))
            .distinct()
            .limit(40)
            .all()
        )
        hint = args.get("company") or args.get("company_query") or ""
        names = [r[0] for r in rows if r[0]]
        names.sort(key=lambda n: -score_match(hint, n))
        return (
            InputField(
                key=key,
                label=label,
                kind="choice",
                options=[InputOption(value=n, label=n) for n in names[:5]],
                placeholder="Company name",
            ),
            None,
        )

    if resolver == "datetime_slots":
        duration = int(args.get("duration_minutes") or 45)
        slots = free_slots(ctx, duration)
        return (
            InputField(
                key=key,
                label=label,
                kind="datetime",
                options=[
                    InputOption(
                        value=s.isoformat(timespec="minutes"),
                        label=s.strftime("%a %b %d, %I:%M %p"),
                        description="Free on your calendar",
                    )
                    for s in slots
                ],
                suggested=slots[0].isoformat(timespec="minutes") if slots else None,
            ),
            None,
        )

    enum_resolvers = {
        "activity_type": (ActivityType, None),
        "ticket_status": (TicketStatus, None),
        "ticket_priority": (TicketPriority, None),
        "priority": (Priority, "medium"),
        "lead_status": (LeadStatus, None),
    }
    if resolver in enum_resolvers:
        enum_cls, suggested = enum_resolvers[resolver]
        return (
            InputField(
                key=key,
                label=label,
                kind="choice",
                options=[
                    InputOption(value=m.value, label=m.value.replace("_", " ").title())
                    for m in enum_cls
                ],
                suggested=suggested,
            ),
            None,
        )

    return (
        InputField(
            key=key, label=label, kind=kind, placeholder=meta.get("placeholder", "")
        ),
        None,
    )


def resolve_missing(
    spec: ToolSpec, args: Dict[str, Any], ctx: ToolContext
) -> Tuple[Dict[str, Any], Optional[InputRequest]]:
    """
    Fill what can be filled deterministically and build ONE request for everything still missing.
    Returns (args, request). ``request`` is None when nothing is missing any more.
    """
    args = dict(args)
    missing = spec.missing(args)
    if not missing:
        return args, None

    fields: List[InputField] = []
    for key in missing:
        f, auto = _field_for(spec, key, args, ctx)
        if auto is not None:
            args[key] = auto
        else:
            fields.append(f)

    if not fields:  # every gap was auto-resolved
        return args, None

    known = ", ".join(
        f"{k.replace('_', ' ')}: {v}"
        for k, v in args.items()
        if v not in (None, "", [])
        and not k.endswith("_query")
        and not isinstance(v, (dict, list))
    )
    question = f"I need a few details to {spec.summary[0].lower() + spec.summary[1:]}."
    if known:
        question += f" (so far: {known})"
    return args, InputRequest(
        question=question, fields=fields, allow_free_text=True, tool=spec.name
    )


def apply_answers(args: Dict[str, Any], answers: Dict[str, Any]) -> Dict[str, Any]:
    """Merge the user's answers into tool args (numbers/ids coerced from strings)."""
    merged = dict(args)
    for k, v in (answers or {}).items():
        if v in (None, ""):
            continue
        if (
            isinstance(v, str)
            and v.strip().lstrip("$").replace(",", "").replace(".", "", 1).isdigit()
        ):
            num = v.strip().lstrip("$").replace(",", "")
            v = float(num) if "." in num else int(num)
        merged[k] = v
    return merged
