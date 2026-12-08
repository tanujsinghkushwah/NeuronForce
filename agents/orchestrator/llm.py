"""Chat model factory (OpenRouter via the OpenAI-compatible API). Overridable in tests."""

from __future__ import annotations

import asyncio
from typing import Any, Callable, Dict, Optional, Tuple

from langchain_core.language_models.chat_models import BaseChatModel

from app.config import settings


class AgentLLMError(RuntimeError):
    """The model could not be reached/configured. Surfaced to the UI as an explicit error."""


_factory: Optional[Callable[[str], BaseChatModel]] = None
# One client per (event loop, model): reuses the HTTP connection pool across calls instead of a new
# TLS handshake per LLM call. httpx async clients are bound to the loop that first used them.
_model_cache: Dict[Tuple[int, str], BaseChatModel] = {}


def reset_model_cache() -> None:
    _model_cache.clear()


def set_model_factory(factory: Optional[Callable[[str], BaseChatModel]]) -> None:
    """Install a factory ``role -> chat model`` (tests use scripted fakes). ``None`` restores default."""
    global _factory
    _factory = factory


def get_chat_model(role: str = "agent") -> BaseChatModel:
    if _factory is not None:
        return _factory(role)
    if not settings.OPENROUTER_API_KEY:
        raise AgentLLMError(
            "AI model unavailable: OPENROUTER_API_KEY is not configured in backend/.env."
        )
    from langchain_openai import ChatOpenAI

    try:
        key: Optional[Tuple[int, str]] = (
            id(asyncio.get_running_loop()),
            settings.AGENT_MODEL,
        )
    except RuntimeError:
        key = None
    if key and key in _model_cache:
        return _model_cache[key]

    model = ChatOpenAI(
        model=settings.AGENT_MODEL,
        api_key=settings.OPENROUTER_API_KEY,  # type: ignore[arg-type]
        base_url=settings.OPENROUTER_BASE_URL,
        temperature=0.2,
        timeout=60,
        max_retries=1,
        stream_usage=True,
        default_headers={
            "HTTP-Referer": settings.FRONTEND_URL,
            "X-Title": "NeuronForce CRM AI Agent",
        },
        extra_body={"usage": {"include": True}},
    )
    if key:
        _model_cache[key] = model
    return model


def usage_from_message(msg: Any) -> dict:
    """Extract tokens and cost from an AIMessage (provider cost if reported, else a price estimate)."""
    um = getattr(msg, "usage_metadata", None) or {}
    tin = int(um.get("input_tokens", 0) or 0)
    tout = int(um.get("output_tokens", 0) or 0)
    meta = getattr(msg, "response_metadata", None) or {}
    token_usage = meta.get("token_usage") or meta.get("usage") or {}
    cost = token_usage.get("cost") if isinstance(token_usage, dict) else None
    estimated = cost is None
    if cost is None:
        cost = (
            tin * settings.AGENT_PRICE_IN_PER_M + tout * settings.AGENT_PRICE_OUT_PER_M
        ) / 1_000_000
    return {
        "input_tokens": tin,
        "output_tokens": tout,
        "cost_usd": float(cost),
        "cost_estimated": 1 if estimated else 0,
        "llm_calls": 1,
    }
