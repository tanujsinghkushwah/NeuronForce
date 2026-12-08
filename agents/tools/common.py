"""Shared helpers for agent tools: enum parsing, date parsing, fuzzy scoring, serializers."""

from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import Any, Dict, Iterable, List, Optional, Sequence, Type, TypeVar

from dateutil import parser as date_parser

from agents.tools.registry import Entity

E = TypeVar("E")

MAX_LIMIT = 50
DEFAULT_LIMIT = 10


def clamp_limit(limit: Optional[int]) -> int:
    if not limit or limit < 1:
        return DEFAULT_LIMIT
    return min(int(limit), MAX_LIMIT)


_ENUM_ALIASES = {
    "won": "closed_won",
    "closed won": "closed_won",
    "lost": "closed_lost",
    "closed lost": "closed_lost",
    "in progress": "in_progress",
    "pending": "pending_customer",
}


def parse_enum(enum_cls: Type[E], value: Any) -> Optional[E]:
    """Case/spacing-insensitive enum lookup. Returns None when it cannot be matched."""
    if value is None or value == "":
        return None
    if isinstance(value, enum_cls):  # type: ignore[arg-type]
        return value
    text = str(value).strip().lower()
    text = _ENUM_ALIASES.get(text, text)
    norm = re.sub(r"[\s\-]+", "_", text)
    for member in enum_cls:  # type: ignore[attr-defined]
        if norm in (member.value.lower(), member.name.lower()):
            return member
    return None


def parse_enum_list(enum_cls: Type[E], values: Any) -> List[E]:
    if values is None:
        return []
    if not isinstance(values, (list, tuple, set)):
        values = [values]
    out = []
    for v in values:
        parsed = parse_enum(enum_cls, v)
        if parsed is not None:
            out.append(parsed)
    return out


def parse_dt(value: Any, *, end_of_day: bool = False) -> Optional[datetime]:
    """Parse ISO/natural date strings into a naive datetime. Supports today/tomorrow/yesterday."""
    if value in (None, ""):
        return None
    if isinstance(value, datetime):
        return value.replace(tzinfo=None)
    text = str(value).strip().lower()
    now = datetime.now()
    base = now.replace(hour=0, minute=0, second=0, microsecond=0)
    rel = {
        "today": base,
        "now": now,
        "tomorrow": base + timedelta(days=1),
        "yesterday": base - timedelta(days=1),
    }
    if text in rel:
        dt = rel[text]
    else:
        # Substitute relative words ("tomorrow 2pm") before handing off to dateutil.
        subbed = str(value)
        for word, day in (
            ("tomorrow", base + timedelta(days=1)),
            ("today", base),
            ("yesterday", base - timedelta(days=1)),
        ):
            subbed = re.sub(
                rf"\b{word}\b", day.strftime("%Y-%m-%d"), subbed, flags=re.IGNORECASE
            )
        try:
            dt = date_parser.parse(subbed, default=base)
        except (ValueError, OverflowError):
            return None
        dt = dt.replace(tzinfo=None)
    if end_of_day and dt.hour == 0 and dt.minute == 0:
        dt = dt.replace(hour=23, minute=59, second=59)
    return dt


def tokens(text: str) -> List[str]:
    return [t for t in re.split(r"[^a-z0-9@.]+", (text or "").lower()) if len(t) > 1]


def score_match(query: str, *texts: Optional[str]) -> float:
    """0..1 fuzzy score of ``query`` against any of ``texts`` (exact > substring > token overlap)."""
    q = (query or "").strip().lower()
    if not q:
        return 0.0
    q_tokens = tokens(q)
    best = 0.0
    for raw in texts:
        t = (raw or "").strip().lower()
        if not t:
            continue
        if q == t:
            return 1.0
        s = 0.0
        if q in t:
            s = 0.85 if len(q) >= 3 else 0.5
        if q_tokens:
            t_tokens = set(tokens(t))
            hit = sum(1 for qt in q_tokens if qt in t_tokens)
            partial = sum(1 for qt in q_tokens if qt not in t_tokens and qt in t)
            overlap = (hit + 0.5 * partial) / len(q_tokens)
            s = max(s, 0.9 * overlap)
        best = max(best, s)
    return round(best, 3)


def iso(dt: Optional[datetime]) -> Optional[str]:
    return dt.isoformat(timespec="minutes") if dt else None


def money(value: Optional[float]) -> str:
    return f"${float(value or 0):,.0f}"


def enum_val(v: Any) -> Any:
    return getattr(v, "value", v)


def full_name(contact: Any) -> str:
    return f"{contact.first_name} {contact.last_name}".strip()


# --- Entities (UI chips + active-entity memory) -------------------------------------------------

_HREFS = {
    "contact": "/contacts",
    "deal": "/deals",
    "ticket": "/tickets",
    "campaign": "/campaigns",
    "event": "/calendar",
}


def make_entity(kind: str, id_: int, label: str) -> Entity:
    return Entity(
        type=kind, id=id_, label=label, href=f"{_HREFS.get(kind, '/')}?highlight={id_}"
    )


def contact_entity(c: Any) -> Entity:
    return make_entity("contact", c.id, full_name(c))


def deal_entity(d: Any) -> Entity:
    return make_entity("deal", d.id, d.title)


def ticket_entity(t: Any) -> Entity:
    return make_entity("ticket", t.id, f"{t.ticket_number or t.id}: {t.title}")


def event_entity(e: Any) -> Entity:
    return make_entity("event", e.id, e.title)


def campaign_entity(c: Any) -> Entity:
    return make_entity("campaign", c.id, c.name)


def dedupe_entities(entities: Iterable[Entity]) -> List[Entity]:
    seen, out = set(), []
    for e in entities:
        key = (e.type, e.id)
        if key not in seen:
            seen.add(key)
            out.append(e)
    return out


# --- Compact record serializers (what the LLM sees: never whole rows/tables) ---------------------


def deal_row(d: Any) -> Dict[str, Any]:
    return {
        "id": d.id,
        "title": d.title,
        "company": d.company,
        "stage": enum_val(d.stage),
        "value": d.value,
        "probability": d.probability,
        "priority": enum_val(d.priority),
        "owner": d.owner,
        "expected_close_date": iso(d.expected_close_date),
    }


def contact_row(c: Any) -> Dict[str, Any]:
    return {
        "id": c.id,
        "name": full_name(c),
        "email": c.email,
        "company": c.company,
        "job_title": c.job_title,
        "lead_status": enum_val(c.lead_status),
        "lead_score": c.lead_score,
        "last_contacted": iso(c.last_contacted),
    }


def ticket_row(t: Any) -> Dict[str, Any]:
    return {
        "id": t.id,
        "number": t.ticket_number,
        "title": t.title,
        "status": enum_val(t.status),
        "priority": enum_val(t.priority),
        "category": enum_val(t.category),
        "assigned_to": t.assigned_to,
        "reporter": t.reporter_name or t.reporter_email,
        "sla_due_at": iso(t.sla_due_at),
        "contact_id": t.contact_id,
        "deal_id": t.deal_id,
    }


def event_row(e: Any) -> Dict[str, Any]:
    return {
        "id": e.id,
        "title": e.title,
        "start": iso(e.start_time),
        "end": iso(e.end_time),
        "type": e.event_type,
        "location": e.location,
        "attendees": e.attendees or [],
        "contact_id": e.contact_id,
        "deal_id": e.deal_id,
    }


def activity_row(a: Any) -> Dict[str, Any]:
    return {
        "id": a.id,
        "type": enum_val(a.type),
        "subject": a.subject,
        "outcome": a.outcome,
        "when": iso(a.completed_at or a.scheduled_at or a.created_at),
        "contact_id": a.contact_id,
        "deal_id": a.deal_id,
    }
