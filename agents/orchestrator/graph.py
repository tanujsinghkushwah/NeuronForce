"""
LangGraph definition for the NeuronForce tool-calling agent.

    START -> agent --(tool calls)--> tools --(deferred writes / questions)--> gate --> agent
               \\--(no tool calls)--> END

* ``agent``  : chat model with the registry's tools bound (token streaming, real usage).
* ``tools``  : runs read/analysis tools immediately; defers writes, external actions and
               questions to the gate (nothing with side effects runs here).
* ``gate``   : the only node that interrupts. It (1) asks the user for missing values with
               choices, (2) shows an approval card for writes/emails, (3) executes approved
               actions. Side effects happen strictly after the last interrupt, because a
               resumed node re-runs from its first line.
"""

from __future__ import annotations

import asyncio
import json
import logging
import time
from typing import Any, Dict, List, Optional, Tuple, cast

from langchain_core.messages import AIMessage, HumanMessage, SystemMessage, ToolMessage
from langchain_core.runnables import RunnableConfig
from langgraph.config import get_stream_writer
from langgraph.graph import END, START, StateGraph
from langgraph.types import interrupt

from app.config import settings

from agents.orchestrator.approvals import build_preview
from agents.orchestrator.llm import AgentLLMError, get_chat_model, usage_from_message
from agents.orchestrator.prompts import build_system_prompt
from agents.orchestrator.state import AgentState
from agents.tools.registry import (
    Entity,
    ToolContext,
    ToolResult,
    ToolSpec,
    get_tool,
    openai_tool_schemas,
    validate_args,
)
from agents.tools.resolvers import apply_answers, resolve_missing

logger = logging.getLogger(__name__)

HISTORY_WINDOW = 40
MAX_TOOL_MESSAGE_CHARS = 8000
# Tools whose structured output is rendered as a rich card in the UI (sent with the step event)
RESULT_CARD_TOOLS = {
    "score_lead",
    "assess_deal_risk",
    "detect_churn_risk",
    "draft_email",
    "summarize_meeting",
    "draft_campaign",
}


# --- helpers ---------------------------------------------------------------------------------------


def _ctx(config: RunnableConfig) -> ToolContext:
    ctx = (config.get("configurable") or {}).get("ctx")
    if ctx is None:  # e.g. LangGraph Studio: no API layer injected a context
        from app.database import SessionLocal

        ctx = ToolContext(db=SessionLocal())
    return ctx


def _emit(event: str, data: Dict[str, Any]) -> None:
    try:
        get_stream_writer()({"event": event, "data": data})
    except Exception:  # not running inside a streaming graph (e.g. plain invoke)
        pass


def _step(id_: str, kind: str, name: str, status: str, **extra: Any) -> Dict[str, Any]:
    return {"id": id_, "kind": kind, "name": name, "status": status, **extra}


def _window(messages: List[Any], keep: int = HISTORY_WINDOW) -> List[Any]:
    """Last ``keep`` messages, starting at a human message so tool-call pairs are never split."""
    if len(messages) <= keep:
        return list(messages)
    cut = len(messages) - keep
    while cut < len(messages) and not isinstance(messages[cut], HumanMessage):
        cut += 1
    return list(messages[cut:]) if cut < len(messages) else list(messages[-keep:])


def _compact(result: ToolResult) -> str:
    payload: Dict[str, Any] = {"ok": result.ok, "summary": result.summary}
    if result.data is not None:
        payload["data"] = result.data
    if result.error:
        payload["error"] = result.error
    text = json.dumps(payload, default=str)
    if len(text) > MAX_TOOL_MESSAGE_CHARS:
        text = (
            text[:MAX_TOOL_MESSAGE_CHARS]
            + '... [truncated: narrow the query or lower limit]"}'
        )
    return text


def _tool_message(call_id: str, name: str, payload: Any) -> ToolMessage:
    content = payload if isinstance(payload, str) else json.dumps(payload, default=str)
    return ToolMessage(content=content, tool_call_id=call_id, name=name)


def _safe_run(spec: ToolSpec, ctx: ToolContext, model: Any) -> ToolResult:
    try:
        return spec.fn(ctx, model)
    except Exception as exc:  # a tool bug must not crash the whole turn
        logger.exception("Agent tool %s failed", spec.name)
        try:
            ctx.db.rollback()
        except Exception:
            pass
        return ToolResult.fail(f"{spec.name} failed: {type(exc).__name__}: {exc}")


def _entity_update(entities: List[Entity]) -> Dict[str, Any]:
    if not entities:
        return {}
    out: Dict[str, Any] = {
        "recent": [{"type": e.type, "id": e.id, "label": e.label} for e in entities]
    }
    by_type: Dict[str, List[Entity]] = {}
    for e in entities:
        by_type.setdefault(e.type, []).append(e)
    for kind, items in by_type.items():
        if (
            len(items) == 1
        ):  # a focused result: this is what "it"/"this deal" now refers to
            out[kind] = {"id": items[0].id, "label": items[0].label}
    return out


def _entities_json(entities: List[Entity]) -> List[Dict[str, Any]]:
    return [e.model_dump() for e in entities]


# --- nodes -----------------------------------------------------------------------------------------


async def agent_node(state: AgentState, config: RunnableConfig) -> Dict[str, Any]:
    ctx = _ctx(config)
    system = build_system_prompt(
        ctx.user_label,
        getattr(ctx.user, "role", None) or "sales_rep",
        state.get("active_entities") or {},
    )
    model = get_chat_model("agent").bind_tools(openai_tool_schemas())
    step_id = f"llm-{state.get('turn', 0)}-{len(state.get('steps') or [])}"
    _emit("step", _step(step_id, "llm", "Reasoning", "running"))
    started = time.perf_counter()
    try:
        response: AIMessage = await model.ainvoke(
            [SystemMessage(content=system)] + _window(state["messages"]), config
        )
    except AgentLLMError:
        raise
    except Exception as exc:
        logger.warning("LLM call failed: %s", exc)
        raise AgentLLMError(f"AI model request failed: {exc}") from exc

    usage = usage_from_message(response)
    latency = int((time.perf_counter() - started) * 1000)
    n_calls = len(response.tool_calls or [])
    step = _step(
        step_id,
        "llm",
        "Reasoning" if n_calls else "Answer",
        "done",
        latency_ms=latency,
        summary=(
            f"Chose {n_calls} tool call{'s' if n_calls != 1 else ''}: "
            + ", ".join(tc["name"] for tc in response.tool_calls)
            if n_calls
            else "Wrote the answer"
        ),
        tokens_in=usage["input_tokens"],
        tokens_out=usage["output_tokens"],
        turn=state.get("turn", 0),
    )
    _emit("step", step)
    return {"messages": [response], "usage": usage, "steps": [step]}


def route_after_agent(state: AgentState) -> str:
    last = state["messages"][-1]
    return "tools" if getattr(last, "tool_calls", None) else END


def _has_earlier_context(messages: List[Any]) -> bool:
    """True when the thread holds more than the current request (earlier turns or tool results)."""
    humans = sum(1 for m in messages if getattr(m, "type", "") == "human")
    return humans > 1 or any(getattr(m, "type", "") == "tool" for m in messages)


async def tools_node(state: AgentState, config: RunnableConfig) -> Dict[str, Any]:
    ctx = _ctx(config)
    last = cast(AIMessage, state["messages"][-1])
    used = state.get("turn_calls", 0)
    turn = state.get("turn", 0)
    messages: List[ToolMessage] = []
    pending: List[Dict[str, Any]] = []
    steps: List[Dict[str, Any]] = []
    entities: List[Entity] = []
    fill_tried: List[str] = list(state.get("fill_tried") or [])
    has_history = _has_earlier_context(state["messages"])

    for call in last.tool_calls:
        name, cid = call["name"], call["id"] or f"call-{call['name']}"
        raw_args = call.get("args") or {}
        spec = get_tool(name)

        if used >= settings.AGENT_MAX_TOOL_CALLS:
            messages.append(
                _tool_message(
                    cid,
                    name,
                    {
                        "ok": False,
                        "error": "Tool budget for this turn is used up. Answer with what you have.",
                    },
                )
            )
            continue
        used += 1

        if spec is None:
            messages.append(
                _tool_message(
                    cid, name, {"ok": False, "error": f"Unknown tool '{name}'."}
                )
            )
            continue

        if spec.risk != "read":  # writes/external: validated & resolved in the gate
            if has_history and name not in fill_tried:
                # LLM-first completion: only the model can read the conversation, so before bothering the
                # user with a form let it fill gaps from earlier turns ("try again", "same email as before").
                _, gap = resolve_missing(spec, dict(raw_args), ctx)
                if gap is not None:
                    fill_tried.append(name)
                    still = [f.key for f in gap.fields]
                    messages.append(
                        _tool_message(
                            cid,
                            name,
                            {
                                "ok": False,
                                "missing_required": still,
                                "instruction": (
                                    f"Not executed yet: required value(s) {still} are missing. Re-read the whole "
                                    "conversation (earlier turns, earlier answers, tool results). If the user already "
                                    "provided them anywhere, call this tool again with ALL known values filled in. "
                                    "If they were genuinely never provided, call the tool again unchanged and the "
                                    "system will ask the user with choices. Do not ask in prose."
                                ),
                            },
                        )
                    )
                    steps.append(
                        _step(
                            cid,
                            "tool",
                            name,
                            "done",
                            summary=f"Checking the conversation for {', '.join(still)}",
                            risk=spec.risk,
                            turn=turn,
                        )
                    )
                    _emit("step", steps[-1])
                    continue
            pending.append(
                {"kind": "write", "call_id": cid, "name": name, "args": raw_args}
            )
            continue

        model_args, err = validate_args(spec, raw_args)
        if err or model_args is None:
            messages.append(_tool_message(cid, name, {"ok": False, "error": err}))
            steps.append(
                _step(
                    cid, "tool", name, "error", summary=err, risk=spec.risk, turn=turn
                )
            )
            _emit("step", steps[-1])
            continue

        _emit(
            "step", _step(cid, "tool", name, "running", args=raw_args, risk=spec.risk)
        )
        started = time.perf_counter()
        result = await asyncio.to_thread(_safe_run, spec, ctx, model_args)
        latency = int((time.perf_counter() - started) * 1000)

        if result.needs_input:  # ask_user or an ambiguity: the gate interrupts
            pending.append(
                {
                    "kind": "input",
                    "call_id": cid,
                    "name": name,
                    "request": result.needs_input.model_dump(),
                }
            )
            _emit(
                "step",
                _step(
                    cid,
                    "input",
                    name,
                    "done",
                    summary="Asking you to choose",
                    latency_ms=latency,
                    turn=turn,
                ),
            )
            continue

        step = _step(
            cid,
            "tool",
            name,
            "done" if result.ok else "error",
            summary=result.summary,
            latency_ms=latency,
            args=raw_args,
            risk=spec.risk,
            entities=_entities_json(result.entities),
            result=result.data if name in RESULT_CARD_TOOLS else None,
            turn=turn,
        )
        steps.append(step)
        _emit("step", step)
        messages.append(_tool_message(cid, name, _compact(result)))
        entities.extend(result.entities)

    update: Dict[str, Any] = {
        "messages": messages,
        "pending": pending,
        "steps": steps,
        "turn_calls": used,
        "fill_tried": fill_tried,
    }
    ents = _entity_update(entities)
    if ents:
        update["active_entities"] = ents
    return update


def route_after_tools(state: AgentState) -> str:
    return "gate" if state.get("pending") else "agent"


def _execute_action(
    ctx: ToolContext, spec: ToolSpec, args: Dict[str, Any]
) -> ToolResult:
    """Run one approved write/external tool. DB writes are committed per tool (failures roll back alone)."""
    model, err = validate_args(spec, args)
    if err or model is None:
        return ToolResult.fail(err or "Invalid arguments")
    result = _safe_run(spec, ctx, model)
    try:
        if result.ok and spec.risk == "write":
            ctx.db.commit()
        elif not result.ok:
            ctx.db.rollback()
    except Exception as exc:
        ctx.db.rollback()
        return ToolResult.fail(f"Could not save changes: {exc}")
    return result


async def gate_node(state: AgentState, config: RunnableConfig) -> Dict[str, Any]:
    ctx = _ctx(config)
    turn = state.get("turn", 0)
    pending: List[Dict[str, Any]] = state.get("pending") or []
    replies: Dict[str, ToolMessage] = {}
    steps: List[Dict[str, Any]] = []
    entities: List[Entity] = []

    # 1) Questions: ask_user calls and ambiguities found by read tools --------------------------------
    for item in (p for p in pending if p["kind"] == "input"):
        answers = interrupt(
            {
                "type": "input_required",
                "call_id": item["call_id"],
                "request": item["request"],
            }
        )
        replies[item["call_id"]] = _tool_message(
            item["call_id"],
            item["name"],
            {
                "ok": True,
                "user_answers": answers,
                "note": "The user answered. Continue the task using these values.",
            },
        )

    # 2) Writes: ask for any missing required values (with choices) ----------------------------------
    ready: List[Tuple[str, ToolSpec, Dict[str, Any]]] = []
    for item in (p for p in pending if p["kind"] == "write"):
        cid, spec = item["call_id"], get_tool(item["name"])
        assert spec is not None
        args: Dict[str, Any] = dict(item["args"])
        cancelled = False
        for _ in range(3):
            args, req = resolve_missing(spec, args, ctx)
            if req is None:
                break
            answers = interrupt(
                {"type": "input_required", "call_id": cid, "request": req.model_dump()}
            )
            if isinstance(answers, dict) and answers.get("_cancel"):
                cancelled = True
                break
            args = apply_answers(args, answers if isinstance(answers, dict) else {})
        if cancelled:
            replies[cid] = _tool_message(
                cid,
                spec.name,
                {
                    "ok": False,
                    "declined": True,
                    "error": "The user cancelled this request. Do not retry unless asked.",
                },
            )
            continue
        still = spec.missing(args)
        if still:
            replies[cid] = _tool_message(
                cid,
                spec.name,
                {"ok": False, "error": f"Missing required values: {still}."},
            )
            continue
        ready.append((cid, spec, args))

    # 3) Approval ----------------------------------------------------------------------------------------
    decisions: Dict[str, Dict[str, Any]] = {}
    if ready:
        previews = [build_preview(spec, cid, args, ctx) for cid, spec, args in ready]
        resume = interrupt({"type": "approval_required", "actions": previews})
        for d in (resume or {}).get("decisions", []):
            decisions[str(d.get("id"))] = d

    # 4) Execute approved actions (DB writes first, external effects last) --------------------------------
    approved: List[Tuple[str, ToolSpec, Dict[str, Any]]] = []
    for cid, spec, args in ready:
        d = decisions.get(cid)
        if d and d.get("approve"):
            if isinstance(d.get("args"), dict):  # user edited fields on the card
                args = {**args, **{k: v for k, v in d["args"].items() if v is not None}}
            approved.append((cid, spec, args))
        else:
            replies[cid] = _tool_message(
                cid,
                spec.name,
                {
                    "ok": False,
                    "declined": True,
                    "error": "The user declined this action. Do not retry unless asked.",
                },
            )
            steps.append(
                _step(
                    cid,
                    "approval",
                    spec.name,
                    "declined",
                    summary="Declined by user",
                    risk=spec.risk,
                    turn=turn,
                )
            )
            _emit("step", steps[-1])

    for cid, spec, args in sorted(
        approved, key=lambda x: 1 if x[1].risk == "external" else 0
    ):
        started = time.perf_counter()
        _emit(
            "step", _step(cid, "tool", spec.name, "running", args=args, risk=spec.risk)
        )
        result = await asyncio.to_thread(_execute_action, ctx, spec, args)
        step = _step(
            cid,
            "tool",
            spec.name,
            "done" if result.ok else "error",
            summary=result.summary,
            latency_ms=int((time.perf_counter() - started) * 1000),
            args=args,
            risk=spec.risk,
            entities=_entities_json(result.entities),
            result=result.data,
            approved=True,
            turn=turn,
        )
        steps.append(step)
        _emit("step", step)
        replies[cid] = _tool_message(cid, spec.name, _compact(result))
        entities.extend(result.entities)

    update: Dict[str, Any] = {
        "messages": list(replies.values()),
        "pending": [],
        "steps": steps,
    }
    ents = _entity_update(entities)
    if ents:
        update["active_entities"] = ents
    return update


# --- graph -----------------------------------------------------------------------------------------


def build_graph(checkpointer: Any = None):
    builder = StateGraph(AgentState)
    builder.add_node("agent", agent_node)
    builder.add_node("tools", tools_node)
    builder.add_node("gate", gate_node)
    builder.add_edge(START, "agent")
    builder.add_conditional_edges(
        "agent", route_after_agent, {"tools": "tools", END: END}
    )
    builder.add_conditional_edges(
        "tools", route_after_tools, {"gate": "gate", "agent": "agent"}
    )
    builder.add_edge("gate", "agent")
    return builder.compile(checkpointer=checkpointer)


# Exposed to LangGraph Studio (langgraph.json). The API layer builds its own checkpointed instance.
ORCHESTRATOR_GRAPH = build_graph()
