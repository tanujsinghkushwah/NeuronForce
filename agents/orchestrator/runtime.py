"""Checkpointed graph instances (one per running event loop)."""

from __future__ import annotations

import asyncio
from typing import Any, Dict

from app.config import settings

from agents.orchestrator.graph import build_graph

_graphs: Dict[int, Any] = {}
_force_memory = False


def use_memory_checkpointer(enabled: bool = True) -> None:
    """Tests: keep conversation state in memory and drop cached graphs."""
    global _force_memory
    _force_memory = enabled
    _graphs.clear()


async def get_graph():
    loop_key = id(asyncio.get_running_loop())
    if loop_key in _graphs:
        return _graphs[loop_key]

    path = settings.AGENT_CHECKPOINT_PATH
    if _force_memory or path == ":memory:":
        from langgraph.checkpoint.memory import InMemorySaver

        saver: Any = InMemorySaver()
    else:
        import aiosqlite
        from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

        conn = await aiosqlite.connect(path)
        saver = AsyncSqliteSaver(conn)
        await saver.setup()

    graph = build_graph(saver)
    _graphs[loop_key] = graph
    return graph
