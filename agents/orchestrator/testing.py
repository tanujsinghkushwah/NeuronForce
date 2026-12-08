"""
Scripted chat model for deterministic tests/evals (no network, no cost).

    model = ScriptedChatModel(script=[tool_call("query_deals", {"stages": ["negotiation"]}), say("Done")])
    set_model_factory(lambda role: model)

Each LLM call consumes the next script item: an ``AIMessage`` or a callable ``(messages) -> AIMessage``
(for scripts that must react to tool output).
"""

from __future__ import annotations

import json
import uuid
from typing import Any, Callable, Iterator, List, Optional, Union, cast

from langchain_core.callbacks import CallbackManagerForLLMRun
from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage, AIMessageChunk, BaseMessage
from langchain_core.outputs import ChatGeneration, ChatGenerationChunk, ChatResult
from pydantic import Field

ScriptItem = Union[AIMessage, Callable[[List[BaseMessage]], AIMessage]]
_USAGE = {"input_tokens": 120, "output_tokens": 24, "total_tokens": 144}


def say(text: str) -> AIMessage:
    return AIMessage(content=text, usage_metadata=dict(_USAGE))


def tool_call(
    name: str, args: Optional[dict] = None, call_id: Optional[str] = None
) -> AIMessage:
    return tools_call([(name, args or {}, call_id)])


def tools_call(calls: list) -> AIMessage:
    return AIMessage(
        content="",
        tool_calls=[
            {
                "name": n,
                "args": a or {},
                "id": i or f"call_{uuid.uuid4().hex[:8]}",
                "type": "tool_call",
            }
            for n, a, i in calls
        ],
        usage_metadata=dict(_USAGE),
    )


class ScriptedChatModel(BaseChatModel):
    script: List[Any] = Field(default_factory=list)
    seen: List[Any] = Field(default_factory=list)  # message lists received, per call
    idx: int = 0

    @property
    def _llm_type(self) -> str:
        return "scripted"

    def bind_tools(self, tools: Any, **kwargs: Any) -> "ScriptedChatModel":
        return self

    def _next(self, messages: List[BaseMessage]) -> AIMessage:
        self.seen.append(list(messages))
        if self.idx >= len(self.script):
            raise AssertionError(
                f"ScriptedChatModel ran out of responses at call #{self.idx + 1}; "
                f"last message: {messages[-1]!r}"
            )
        item = self.script[self.idx]
        self.idx += 1
        return cast(AIMessage, item(messages) if callable(item) else item)

    def _generate(
        self,
        messages: List[BaseMessage],
        stop: Optional[List[str]] = None,
        run_manager: Optional[CallbackManagerForLLMRun] = None,
        **kwargs: Any,
    ) -> ChatResult:
        return ChatResult(generations=[ChatGeneration(message=self._next(messages))])

    def _stream(
        self,
        messages: List[BaseMessage],
        stop: Optional[List[str]] = None,
        run_manager: Optional[CallbackManagerForLLMRun] = None,
        **kwargs: Any,
    ) -> Iterator[ChatGenerationChunk]:
        msg = self._next(messages)
        if msg.tool_calls:
            yield ChatGenerationChunk(
                message=AIMessageChunk(
                    content="",
                    tool_call_chunks=[
                        {
                            "name": tc["name"],
                            "args": json.dumps(tc["args"]),
                            "id": tc["id"],
                            "index": i,
                        }
                        for i, tc in enumerate(msg.tool_calls)
                    ],
                    usage_metadata=msg.usage_metadata,
                )
            )
            return
        words = str(msg.content).split(" ")
        for i, w in enumerate(words):
            last = i == len(words) - 1
            yield ChatGenerationChunk(
                message=AIMessageChunk(
                    content=w + ("" if last else " "),
                    usage_metadata=msg.usage_metadata if last else None,
                )
            )
