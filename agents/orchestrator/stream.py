"""
Run one agent turn (or a resume after an interrupt) and translate LangGraph output into UI events:

    token | step | approval_required | input_required | message_done | telemetry | error

The API layer formats each ``{"event", "data"}`` dict as a Server-Sent Event.
"""

from __future__ import annotations

import logging
import time
from typing import Any, AsyncIterator, Dict, List, Optional

from langchain_core.messages import AIMessage, AIMessageChunk, HumanMessage
from langgraph.errors import GraphRecursionError
from langgraph.types import Command

from agents.orchestrator.llm import AgentLLMError
from agents.tools.registry import ToolContext

logger = logging.getLogger(__name__)

Event = Dict[str, Any]


def message_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        return "".join(
            p.get("text", "") if isinstance(p, dict) else str(p) for p in content
        )
    return ""


def history_from_values(values: Dict[str, Any]) -> List[Dict[str, Any]]:
    """Rebuild the visible conversation (user/assistant messages + their steps) from a checkpoint."""
    steps = values.get("steps") or []
    out: List[Dict[str, Any]] = []
    turn = 0
    for m in values.get("messages") or []:
        if isinstance(m, HumanMessage):
            turn += 1
            out.append(
                {
                    "id": m.id,
                    "role": "user",
                    "text": message_text(m.content),
                    "turn": turn,
                }
            )
        elif (
            isinstance(m, AIMessage)
            and not m.tool_calls
            and message_text(m.content).strip()
        ):
            out.append(
                {
                    "id": m.id,
                    "role": "assistant",
                    "text": message_text(m.content),
                    "turn": turn,
                    "steps": [s for s in steps if s.get("turn") == turn],
                }
            )
    return out


def telemetry_from_values(
    values: Dict[str, Any], model: str, wall_ms: int
) -> Dict[str, Any]:
    usage = values.get("usage") or {}
    turn = values.get("turn", 0)
    step_ms = sum(
        s.get("latency_ms", 0) or 0
        for s in values.get("steps") or []
        if s.get("turn") == turn
    )
    tool_calls = sum(
        1
        for s in values.get("steps") or []
        if s.get("turn") == turn and s.get("kind") == "tool"
    )
    return {
        "model": model,
        "input_tokens": usage.get("input_tokens", 0),
        "output_tokens": usage.get("output_tokens", 0),
        "llm_calls": usage.get("llm_calls", 0),
        "cost_usd": round(float(usage.get("cost_usd", 0.0)), 6),
        "cost_estimated": bool(usage.get("cost_estimated", 0)),
        "tool_calls": tool_calls,
        "latency_ms": max(wall_ms, step_ms),
    }


def interrupts_from_state(state: Any) -> List[Dict[str, Any]]:
    return [
        i.value
        for t in getattr(state, "tasks", ())
        for i in getattr(t, "interrupts", ())
    ]


async def stream_turn(
    graph: Any,
    *,
    thread_id: str,
    ctx: ToolContext,
    model_name: str,
    user_message: Optional[str] = None,
    resume: Any = None,
    turn: int = 1,
) -> AsyncIterator[Event]:
    config = {
        "configurable": {"thread_id": thread_id, "ctx": ctx},
        "recursion_limit": 40,
    }
    if resume is not None:
        graph_input: Any = Command(resume=resume)
    else:
        graph_input = {
            "messages": [HumanMessage(content=user_message or "")],
            "turn": turn,
            "turn_calls": 0,
            "fill_tried": [],
            "pending": [],
            "usage": {"reset": True},
        }

    started = time.perf_counter()
    try:
        async for mode, payload in graph.astream(
            graph_input, config, stream_mode=["messages", "custom"]
        ):
            if mode == "custom":
                if isinstance(payload, dict) and "event" in payload:
                    yield payload
            elif mode == "messages":
                chunk, meta = payload
                if (
                    meta.get("langgraph_node") == "agent"
                    and isinstance(chunk, (AIMessageChunk, AIMessage))
                    and not getattr(chunk, "tool_call_chunks", None)
                    and not getattr(chunk, "tool_calls", None)
                ):
                    text = message_text(chunk.content)
                    if text:
                        yield {"event": "token", "data": {"text": text}}
    except AgentLLMError as exc:
        yield {
            "event": "error",
            "data": {"message": str(exc), "code": "llm_unavailable", "retryable": True},
        }
        return
    except GraphRecursionError:
        yield {
            "event": "error",
            "data": {
                "message": "The request needed too many steps. Try a narrower question.",
                "code": "too_many_steps",
            },
        }
        return
    except Exception as exc:  # pragma: no cover - defensive
        logger.exception("Agent turn failed")
        yield {
            "event": "error",
            "data": {
                "message": f"Agent error: {type(exc).__name__}: {exc}",
                "code": "internal",
            },
        }
        return

    state = await graph.aget_state(config)
    values = state.values or {}
    wall_ms = int((time.perf_counter() - started) * 1000)
    telemetry = telemetry_from_values(values, model_name, wall_ms)

    interrupts = interrupts_from_state(state)
    if interrupts:
        payload = interrupts[0]
        kind = (
            "approval_required"
            if payload.get("type") == "approval_required"
            else "input_required"
        )
        yield {"event": kind, "data": payload}
        yield {"event": "telemetry", "data": telemetry}
        return

    final = ""
    for m in reversed(values.get("messages") or []):
        if isinstance(m, AIMessage) and not m.tool_calls:
            final = message_text(m.content)
            break
    yield {"event": "telemetry", "data": telemetry}
    yield {
        "event": "message_done",
        "data": {
            "text": final,
            "entities": (values.get("active_entities") or {}).get("recent", []),
        },
    }
