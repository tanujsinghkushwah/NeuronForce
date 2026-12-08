"""Graph state for the tool-calling agent."""

from __future__ import annotations

import operator
from typing import Annotated, Any, Dict, List, TypedDict

from typing_extensions import Required

from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages

RECENT_CAP = 8


def merge_entities(
    old: Dict[str, Any] | None, new: Dict[str, Any] | None
) -> Dict[str, Any]:
    """Active entities: last referenced record of each type, plus a capped 'recent' list."""
    merged = dict(old or {})
    for key, value in (new or {}).items():
        if key == "recent":
            seen, recent = set(), []
            for e in list(merged.get("recent", [])) + list(value):
                k = (e["type"], e["id"])
                if k in seen:
                    recent = [r for r in recent if (r["type"], r["id"]) != k]
                seen.add(k)
                recent.append(e)
            merged["recent"] = recent[-RECENT_CAP:]
        else:
            merged[key] = value
    return merged


def merge_usage(
    old: Dict[str, Any] | None, new: Dict[str, Any] | None
) -> Dict[str, Any]:
    """Per-turn usage. A ``reset`` marker (sent with the turn input) starts a fresh counter."""
    new = dict(new or {})
    if new.pop("reset", False):
        return new
    out = dict(old or {})
    for k, v in new.items():
        if isinstance(v, (int, float)):
            out[k] = out.get(k, 0) + v
        else:
            out[k] = v
    return out


class AgentState(TypedDict, total=False):
    messages: Required[Annotated[List[AnyMessage], add_messages]]
    active_entities: Annotated[Dict[str, Any], merge_entities]
    # Tool calls the tools node deferred to the gate (writes, missing inputs, ask_user)
    pending: List[Dict[str, Any]]
    # UI/telemetry event log (append-only, survives reloads through the checkpoint)
    steps: Annotated[List[Dict[str, Any]], operator.add]
    usage: Annotated[Dict[str, Any], merge_usage]
    turn: int
    turn_calls: int
    # Write tools already sent back to the model this turn to fill gaps from the conversation
    fill_tried: List[str]
