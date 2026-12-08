"""Human-readable previews (create payload / field diff / email) for the approval card."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from app.models.calendar import CalendarEvent
from app.models.contact import Contact
from app.models.deal import Deal
from app.models.ticket import Ticket

from agents.tools.common import enum_val, full_name, iso
from agents.tools.registry import ToolContext, ToolSpec

# update/cancel tools: (model, id argument, label getter, arg -> model attribute overrides)
TARGETS = {
    "update_deal": (Deal, "deal_id", lambda d: d.title, {}),
    "update_contact": (Contact, "contact_id", full_name, {}),
    "update_meeting": (
        CalendarEvent,
        "event_id",
        lambda e: e.title,
        {"start": "start_time", "end": "end_time"},
    ),
    "cancel_meeting": (CalendarEvent, "event_id", lambda e: e.title, {}),
    "update_ticket": (
        Ticket,
        "ticket_id",
        lambda t: f"{t.ticket_number}: {t.title}",
        {},
    ),
}

_TYPE_NAMES = {
    "deals": "deal",
    "contacts": "contact",
    "calendar_events": "event",
    "tickets": "ticket",
}
EDITABLE_TEXT = {
    "subject",
    "body",
    "title",
    "description",
    "notes",
    "internal_notes",
    "location",
    "name",
}
HIDDEN = {"contact_query", "deal_query", "ticket_query", "event_query"}


def _label(key: str) -> str:
    return key.replace("_id", "").replace("_", " ").capitalize()


def _plain(v: Any) -> Any:
    v = enum_val(v)
    if isinstance(v, datetime):
        return iso(v)
    return v


def _field_type(key: str, value: Any) -> str:
    if key in ("body", "description", "notes", "internal_notes"):
        return "textarea"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, (int, float)) and not key.endswith("_id"):
        return "number"
    if key in ("start", "end", "due_date", "expected_close_date"):
        return "datetime"
    return "text"


def build_preview(
    spec: ToolSpec, call_id: str, args: Dict[str, Any], ctx: ToolContext
) -> Dict[str, Any]:
    clean = {
        k: v for k, v in args.items() if v not in (None, "", []) and k not in HIDDEN
    }
    preview: Dict[str, Any] = {
        "id": call_id,
        "tool": spec.name,
        "risk": spec.risk,
        "title": spec.summary,
        "args": clean,
        "kind": "create",
        "target": None,
        "fields": [],
        "diff": [],
    }

    if spec.name == "send_email":
        preview["kind"] = "email"
        contact: Optional[Contact] = (
            ctx.db.query(Contact).filter(Contact.id == clean.get("contact_id")).first()
            if clean.get("contact_id")
            else None
        )
        to = clean.get("to_address") or (contact.email if contact else None)
        preview["target"] = {
            "type": "contact" if contact else "address",
            "id": contact.id if contact else None,
            "label": f"{full_name(contact)} <{to}>" if contact else to,
        }
        preview["fields"] = [
            {
                "key": "to_address",
                "label": "To",
                "value": to,
                "type": "text",
                "editable": True,
            },
            {
                "key": "subject",
                "label": "Subject",
                "value": clean.get("subject", ""),
                "type": "text",
                "editable": True,
            },
            {
                "key": "body",
                "label": "Body",
                "value": clean.get("body", ""),
                "type": "textarea",
                "editable": True,
            },
        ]
        if contact and not to:
            preview["warning"] = f"{full_name(contact)} has no email address on file."
        return preview

    target = TARGETS.get(spec.name)
    if target:
        model, id_key, label_fn, remap = target
        row = ctx.db.query(model).filter(model.id == clean.get(id_key)).first()
        if row is not None:
            preview["target"] = {
                "type": _TYPE_NAMES.get(model.__tablename__, model.__tablename__),
                "id": row.id,
                "label": label_fn(row),
            }
        if spec.name == "cancel_meeting":
            preview["kind"] = "delete"
        else:
            preview["kind"] = "update"
            for key, new in clean.items():
                if key == id_key:
                    continue
                old = (
                    _plain(getattr(row, remap.get(key, key), None))
                    if row is not None
                    else None
                )
                preview["diff"].append(
                    {
                        "key": key,
                        "label": _label(key),
                        "from": old,
                        "to": new,
                        "type": _field_type(key, new),
                    }
                )
        return preview

    # create-style tools: show every provided value, editable
    for key, value in clean.items():
        if isinstance(value, (dict, list)):
            continue
        preview["fields"].append(
            {
                "key": key,
                "label": _label(key),
                "value": value,
                "type": _field_type(key, value),
                "editable": not key.endswith("_id"),
            }
        )
    return preview
