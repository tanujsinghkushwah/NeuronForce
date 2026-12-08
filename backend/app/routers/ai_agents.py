"""
AI Agents API Router

* /threads...   conversations with the tool-calling agent, streamed over Server-Sent Events
* /capabilities tool registry metadata (drives the UI side panel)
* /tasks, /stats  one-shot quick-launcher tasks and telemetry
"""

import json
import sys
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, AsyncIterator, Dict, List, Optional

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy import desc, func
from sqlalchemy.orm import Session

import app.database as app_db
from app.auth import get_optional_current_user
from app.config import settings
from app.database import get_db
from app.models.agent import AgentThread, AIAgentTask
from app.models.enums import AgentTaskStatus
from app.models.user import User
from app.schemas import AIAgentTaskCreate, AIAgentTaskResponse
from app.services.ai_service import run_ai_task

# The agents package lives at the repo root, next to backend/
_REPO_ROOT = Path(__file__).resolve().parent.parent.parent.parent
if str(_REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(_REPO_ROOT))

router = APIRouter(prefix="/api/ai-agents", tags=["AI Agents"])


@router.get("/tasks", response_model=List[AIAgentTaskResponse])
def list_ai_tasks(
    skip: int = 0,
    limit: int = 20,
    task_type: Optional[str] = None,
    status: Optional[str] = None,
    db: Session = Depends(get_db),
):
    """List AI agent tasks with optional filtering."""
    query = db.query(AIAgentTask)
    if task_type:
        query = query.filter(AIAgentTask.task_type == task_type)
    if status:
        query = query.filter(AIAgentTask.status == status)
    return query.order_by(desc(AIAgentTask.created_at)).offset(skip).limit(limit).all()


@router.post("/tasks", response_model=AIAgentTaskResponse)
def create_ai_task(task: AIAgentTaskCreate, db: Session = Depends(get_db)):
    """Create and execute an AI agent task via OpenRouter (with simulation fallback)."""
    start_time = time.time()
    result = run_ai_task(task.task_type, task.input_data or {})
    elapsed_ms = int((time.time() - start_time) * 1000)

    db_task = AIAgentTask(
        task_type=task.task_type,
        status=AgentTaskStatus.COMPLETED,
        input_data=task.input_data or {},
        output_data=result["output"],
        confidence_score=result["confidence"],
        cost_estimate=result["cost"] * 1.1,
        actual_cost=result["cost"],
        latency_ms=result.get("latency_ms", elapsed_ms),
        triggered_by=task.triggered_by or "user",
        completed_at=datetime.now(timezone.utc),
    )
    db.add(db_task)
    db.commit()
    db.refresh(db_task)

    # Attach model metadata to response without breaking schema
    db_task.output_data = {
        **db_task.output_data,
        "_meta": {
            "model": result.get("model", "simulation"),
            "is_real_ai": result.get("is_real_ai", False),
        },
    }
    return db_task


# =================================================================================================
# Conversations (tool-calling agent, SSE)
# =================================================================================================


def agent_user(
    user: Optional[User] = Depends(get_optional_current_user),
) -> Optional[User]:
    if settings.AGENT_REQUIRE_AUTH and user is None:
        raise HTTPException(
            status_code=401, detail="Authentication required to use the AI agent."
        )
    return user


def _owner_key(user: Optional[User]) -> str:
    return f"user:{user.id}" if user else "anonymous"


def _thread_or_404(db: Session, thread_id: str, user: Optional[User]) -> AgentThread:
    thread = (
        db.query(AgentThread)
        .filter(AgentThread.id == thread_id, AgentThread.owner_key == _owner_key(user))
        .first()
    )
    if not thread:
        raise HTTPException(status_code=404, detail="Conversation not found.")
    return thread


def _thread_dict(t: AgentThread) -> Dict[str, Any]:
    return {
        "id": t.id,
        "title": t.title,
        "last_message_preview": t.last_message_preview,
        "turn_count": t.turn_count,
        "created_at": t.created_at.isoformat() if t.created_at else None,
        "updated_at": t.updated_at.isoformat() if t.updated_at else None,
    }


class ThreadCreate(BaseModel):
    title: Optional[str] = None


class MessageIn(BaseModel):
    message: str = Field(min_length=1, max_length=8000)


class ResumeIn(BaseModel):
    # approval_required -> decisions; input_required -> answers
    decisions: Optional[List[Dict[str, Any]]] = None
    answers: Optional[Dict[str, Any]] = None
    cancel: bool = False


@router.get("/capabilities")
def get_capabilities():
    """What the agent can do: tools grouped by domain with their risk level."""
    from agents.tools.registry import capabilities

    return {
        **capabilities(),
        "model": settings.AGENT_MODEL,
        "ai_enabled": bool(settings.OPENROUTER_API_KEY),
    }


@router.get("/threads")
def list_threads(
    limit: int = 50,
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(agent_user),
):
    rows = (
        db.query(AgentThread)
        .filter(AgentThread.owner_key == _owner_key(user))
        .order_by(desc(AgentThread.updated_at))
        .limit(min(max(limit, 1), 200))
        .all()
    )
    return [_thread_dict(t) for t in rows]


@router.post("/threads")
def create_thread(
    body: ThreadCreate,
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(agent_user),
):
    thread = AgentThread(
        id=str(uuid.uuid4()),
        owner_key=_owner_key(user),
        title=(body.title or "New conversation")[:200],
        turn_count=0,
    )
    db.add(thread)
    db.commit()
    db.refresh(thread)
    return _thread_dict(thread)


@router.get("/threads/{thread_id}")
async def get_thread(
    thread_id: str,
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(agent_user),
):
    """Conversation history rebuilt from the checkpoint, plus any question/approval still waiting."""
    from agents.orchestrator.runtime import get_graph
    from agents.orchestrator.stream import history_from_values, interrupts_from_state

    thread = _thread_or_404(db, thread_id, user)
    graph = await get_graph()
    state = await graph.aget_state({"configurable": {"thread_id": thread.id}})
    waiting = interrupts_from_state(state)
    return {
        **_thread_dict(thread),
        "messages": history_from_values(state.values or {}),
        "pending": waiting[0] if waiting else None,
    }


@router.delete("/threads/{thread_id}")
async def delete_thread(
    thread_id: str,
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(agent_user),
):
    from agents.orchestrator.runtime import get_graph

    thread = _thread_or_404(db, thread_id, user)
    try:
        graph = await get_graph()
        await graph.checkpointer.adelete_thread(thread.id)  # type: ignore[union-attr]
    except Exception:
        pass
    db.delete(thread)
    db.commit()
    return {"status": "deleted", "id": thread_id}


def _sse(event: str, data: Dict[str, Any]) -> str:
    return f"event: {event}\ndata: {json.dumps(data, default=str)}\n\n"


async def _close_dangling_tool_calls(graph: Any, config: Dict[str, Any]) -> None:
    """
    If a previous turn was abandoned (browser closed mid-run, a question never answered) the checkpoint can
    end on an assistant message whose tool calls have no replies, which providers reject. Close them out.
    """
    from langchain_core.messages import AIMessage, ToolMessage

    state = await graph.aget_state(config)
    msgs = (state.values or {}).get("messages") or []
    answered = {m.tool_call_id for m in msgs if isinstance(m, ToolMessage)}
    dangling = []
    for m in msgs:
        if isinstance(m, AIMessage):
            dangling = [tc for tc in (m.tool_calls or []) if tc["id"] not in answered]
    if dangling:
        await graph.aupdate_state(
            config,
            {
                "messages": [
                    ToolMessage(
                        content=json.dumps(
                            {
                                "ok": False,
                                "error": "Abandoned: the user moved on before this finished.",
                            }
                        ),
                        tool_call_id=tc["id"],
                        name=tc["name"],
                    )
                    for tc in dangling
                ],
                "pending": [],
            },
            as_node="gate",
        )


async def _run_stream(
    thread_id: str,
    user: Optional[User],
    *,
    message: Optional[str] = None,
    resume: Any = None,
) -> AsyncIterator[str]:
    """Run one turn/resume with its own DB session and yield SSE frames."""
    from agents.orchestrator.runtime import get_graph
    from agents.orchestrator.stream import stream_turn
    from agents.tools.registry import ToolContext

    db_gen = app_db.get_db()
    db = next(db_gen)
    started = time.perf_counter()
    try:
        thread = db.query(AgentThread).filter(AgentThread.id == thread_id).first()
        graph = await get_graph()
        config = {"configurable": {"thread_id": thread_id}}

        if message is not None:
            await _close_dangling_tool_calls(graph, config)
            state = await graph.aget_state(config)
            turn = (
                sum(
                    1
                    for m in (state.values or {}).get("messages", [])
                    if getattr(m, "type", "") == "human"
                )
                + 1
            )
            if thread:
                if (thread.title or "New conversation") == "New conversation":
                    thread.title = message.strip().replace("\n", " ")[:60]
                thread.last_message_preview = message.strip()[:300]
                thread.turn_count = turn
                db.commit()
            yield _sse(
                "thread",
                {
                    "id": thread_id,
                    "title": thread.title if thread else None,
                    "turn": turn,
                },
            )
        else:
            state = await graph.aget_state(config)
            turn = (state.values or {}).get("turn", 1)

        ctx = ToolContext(db=db, user=user)
        final_text, telemetry, finished = "", {}, False
        async for ev in stream_turn(
            graph,
            thread_id=thread_id,
            ctx=ctx,
            model_name=settings.AGENT_MODEL,
            user_message=message,
            resume=resume,
            turn=turn,
        ):
            if ev["event"] == "telemetry":
                telemetry = ev["data"]
            if ev["event"] == "message_done":
                final_text, finished = ev["data"].get("text", ""), True
            yield _sse(ev["event"], ev["data"])

        if thread:
            if finished and final_text:
                thread.last_message_preview = final_text.strip()[:300]
            db.commit()
        if finished:
            _record_task(db, thread_id, user, message, final_text, telemetry, started)
    except (
        Exception
    ) as exc:  # pragma: no cover - last-resort guard so the stream always terminates cleanly
        yield _sse(
            "error",
            {
                "message": f"Agent error: {type(exc).__name__}: {exc}",
                "code": "internal",
            },
        )
    finally:
        db_gen.close()


def _record_task(
    db: Session,
    thread_id: str,
    user: Optional[User],
    message: Optional[str],
    reply: str,
    telemetry: Dict[str, Any],
    started: float,
) -> None:
    """One telemetry row per completed turn for the Task Execution Log (real cost and latency)."""
    try:
        db.add(
            AIAgentTask(
                task_type="autonomous_chat",
                status=AgentTaskStatus.COMPLETED,
                input_data={"message": message, "thread_id": thread_id},
                output_data={"reply": reply[:2000], "_meta": telemetry},
                cost_estimate=telemetry.get("cost_usd"),
                actual_cost=telemetry.get("cost_usd"),
                latency_ms=telemetry.get("latency_ms")
                or int((time.perf_counter() - started) * 1000),
                triggered_by=(user.full_name if user else "anonymous")[:100],
                completed_at=datetime.now(timezone.utc),
            )
        )
        db.commit()
    except Exception:
        db.rollback()


_SSE_HEADERS = {
    "Cache-Control": "no-cache",
    "X-Accel-Buffering": "no",
    "Connection": "keep-alive",
}


@router.post("/threads/{thread_id}/messages")
async def send_message(
    thread_id: str,
    body: MessageIn,
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(agent_user),
):
    """Send a user message; the response is an SSE stream of token/step/approval/input events."""
    thread = _thread_or_404(db, thread_id, user)
    return StreamingResponse(
        _run_stream(thread.id, user, message=body.message),
        media_type="text/event-stream",
        headers=_SSE_HEADERS,
    )


@router.post("/threads/{thread_id}/resume")
async def resume_thread(
    thread_id: str,
    body: ResumeIn,
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(agent_user),
):
    """Answer the pending question (answers) or approve/reject the proposed actions (decisions)."""
    from agents.orchestrator.runtime import get_graph
    from agents.orchestrator.stream import interrupts_from_state

    thread = _thread_or_404(db, thread_id, user)
    graph = await get_graph()
    state = await graph.aget_state({"configurable": {"thread_id": thread.id}})
    waiting = interrupts_from_state(state)
    if not waiting:
        raise HTTPException(
            status_code=409,
            detail="Nothing is waiting for an answer in this conversation.",
        )

    kind = waiting[0].get("type")
    if kind == "approval_required":
        resume: Any = {"decisions": [] if body.cancel else (body.decisions or [])}
    else:
        resume = {"_cancel": True} if body.cancel else (body.answers or {})
    return StreamingResponse(
        _run_stream(thread.id, user, resume=resume),
        media_type="text/event-stream",
        headers=_SSE_HEADERS,
    )


class LegacyChatIn(BaseModel):
    message: str
    session_id: Optional[str] = None


@router.post("/chat")
async def chat_once(
    body: LegacyChatIn,
    db: Session = Depends(get_db),
    user: Optional[User] = Depends(agent_user),
):
    """
    Non-streaming convenience wrapper (scripts, evals, quick integrations): runs one turn to the first
    stopping point and returns the reply, steps, telemetry and anything still waiting on the user.
    """
    thread = None
    if body.session_id:
        thread = (
            db.query(AgentThread)
            .filter(
                AgentThread.id == body.session_id,
                AgentThread.owner_key == _owner_key(user),
            )
            .first()
        )
    if thread is None:
        thread = AgentThread(
            id=body.session_id or str(uuid.uuid4()),
            owner_key=_owner_key(user),
            turn_count=0,
        )
        db.add(thread)
        db.commit()

    out: Dict[str, Any] = {
        "thread_id": thread.id,
        "reply": "",
        "status": "completed",
        "steps": [],
        "pending": None,
        "telemetry": {},
    }
    async for frame in _run_stream(thread.id, user, message=body.message):
        event, _, rest = frame.partition("\n")
        data = json.loads(rest[len("data: ") :].strip())
        name = event[len("event: ") :]
        if name == "step" and data.get("status") != "running":
            out["steps"].append(data)
        elif name == "message_done":
            out["reply"] = data.get("text", "")
        elif name in ("approval_required", "input_required"):
            out["status"], out["pending"] = "awaiting_" + name.split("_")[0], data
        elif name == "telemetry":
            out["telemetry"] = data
        elif name == "error":
            out["status"], out["error"] = "error", data.get("message")
    return out


@router.get("/stats")
def get_ai_stats(db: Session = Depends(get_db)):
    """Get AI agent performance and telemetry statistics."""
    total_tasks = db.query(AIAgentTask).count()
    completed = (
        db.query(AIAgentTask)
        .filter(AIAgentTask.status == AgentTaskStatus.COMPLETED)
        .count()
    )
    failed = (
        db.query(AIAgentTask)
        .filter(AIAgentTask.status == AgentTaskStatus.FAILED)
        .count()
    )
    running = (
        db.query(AIAgentTask)
        .filter(AIAgentTask.status == AgentTaskStatus.RUNNING)
        .count()
    )

    total_cost = db.query(func.coalesce(func.sum(AIAgentTask.actual_cost), 0)).scalar()
    avg_latency = (
        db.query(func.coalesce(func.avg(AIAgentTask.latency_ms), 0))
        .filter(AIAgentTask.latency_ms.isnot(None))
        .scalar()
    )
    avg_confidence = (
        db.query(func.coalesce(func.avg(AIAgentTask.confidence_score), 0))
        .filter(AIAgentTask.confidence_score.isnot(None))
        .scalar()
    )

    cost_by_type = (
        db.query(
            AIAgentTask.task_type,
            func.sum(AIAgentTask.actual_cost),
            func.count(AIAgentTask.id),
            func.avg(AIAgentTask.latency_ms),
        )
        .group_by(AIAgentTask.task_type)
        .all()
    )

    from app.config import settings

    return {
        "total_tasks": total_tasks,
        "completed": completed,
        "failed": failed,
        "running": running,
        "success_rate": (
            round(completed / total_tasks * 100, 1) if total_tasks > 0 else 0
        ),
        "total_cost": round(total_cost, 4),
        "avg_latency_ms": round(avg_latency, 0),
        "avg_confidence": round(avg_confidence, 2),
        "ai_model": settings.OPENROUTER_MODEL,
        "real_ai_enabled": bool(settings.OPENROUTER_API_KEY),
        "cost_by_type": [
            {
                "type": c[0].value if hasattr(c[0], "value") else c[0],
                "cost": round(c[1] or 0, 4),
                "count": c[2],
                "avg_latency": round(c[3] or 0, 0),
            }
            for c in cost_by_type
        ],
        "cost_efficiency": {
            "cost_per_task": (
                round(total_cost / total_tasks, 4) if total_tasks > 0 else 0
            ),
            "roi_estimate": round(total_cost * 150, 2),
            "time_saved_hours": round(total_tasks * 0.5, 1),
        },
    }
