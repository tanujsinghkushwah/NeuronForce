"""
Typed tool registry for NeuronForce agents.

A capability is added by declaring one function with ``@agent_tool``. The registry then
generates the LLM tool schemas, the ``/capabilities`` payload, missing-field detection
(``ask_user`` choices) and risk metadata used by the approval gate.

Contract
--------
* every tool has a Pydantic ``args`` model and returns a :class:`ToolResult`;
* ``risk`` is ``read`` (auto-run), ``write`` (needs approval) or ``external`` (needs approval,
  leaves the system, e.g. email);
* ``required`` lists the argument names that MUST be known before the tool may run. The graph
  asks the user for any that are missing instead of letting the model guess.
"""

from __future__ import annotations

import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Literal, Optional, Type

from pydantic import BaseModel, ValidationError

_BACKEND_DIR = Path(__file__).resolve().parent.parent.parent / "backend"
if str(_BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(_BACKEND_DIR))

Risk = Literal["read", "write", "external"]


class Entity(BaseModel):
    """A CRM record referenced by a tool result (used for UI chips and active-entity memory)."""

    type: str
    id: int
    label: str
    href: str = ""


class InputOption(BaseModel):
    value: Any
    label: str
    description: str = ""


class InputField(BaseModel):
    key: str
    label: str
    kind: Literal[
        "choice", "multi_choice", "entity", "date", "datetime", "number", "text"
    ] = "text"
    options: List[InputOption] = []
    suggested: Any = None
    required: bool = True
    placeholder: str = ""


class InputRequest(BaseModel):
    """Payload of an ``input_required`` event: the agent needs the user to choose or supply values."""

    question: str
    fields: List[InputField]
    allow_free_text: bool = False
    tool: Optional[str] = None


class ToolResult(BaseModel):
    ok: bool = True
    data: Any = None
    summary: str = ""
    entities: List[Entity] = []
    error: Optional[str] = None
    # Set when the tool found an ambiguity that only the user can resolve.
    needs_input: Optional[InputRequest] = None

    @classmethod
    def fail(cls, error: str) -> "ToolResult":
        return cls(ok=False, error=error, summary=error)


@dataclass
class ToolContext:
    """Per-run dependencies handed to every tool (never created inside a tool)."""

    db: Any
    user: Any = None
    now: Any = None

    @property
    def user_label(self) -> str:
        return getattr(self.user, "full_name", None) or "NeuronForce User"


@dataclass
class ToolSpec:
    name: str
    description: str
    domain: str
    risk: Risk
    args_model: Type[BaseModel]
    fn: Callable[[ToolContext, Any], ToolResult]
    required: List[str] = field(default_factory=list)
    # Field metadata used to build choices when a required value is missing.
    fields: Dict[str, Dict[str, Any]] = field(default_factory=dict)
    # required field -> alternative fields that also satisfy it (e.g. contact_id <- to_address)
    satisfied_by: Dict[str, List[str]] = field(default_factory=dict)
    summary: str = ""

    def openai_schema(self) -> Dict[str, Any]:
        schema = self.args_model.model_json_schema()
        schema.pop("title", None)
        for prop in schema.get("properties", {}).values():
            prop.pop("title", None)
        return {
            "type": "function",
            "function": {
                "name": self.name,
                "description": self.description,
                "parameters": schema,
            },
        }

    def missing(self, args: Dict[str, Any]) -> List[str]:
        out = []
        for k in self.required:
            if args.get(k) not in (None, "", []):
                continue
            if any(
                args.get(alt) not in (None, "", [])
                for alt in self.satisfied_by.get(k, [])
            ):
                continue
            out.append(k)
        return out

    def validate(self, args: Dict[str, Any]) -> BaseModel:
        return self.args_model(**args)


_REGISTRY: Dict[str, ToolSpec] = {}


def agent_tool(
    *,
    name: str,
    description: str,
    domain: str,
    risk: Risk = "read",
    args: Type[BaseModel],
    required: Optional[List[str]] = None,
    fields: Optional[Dict[str, Dict[str, Any]]] = None,
    satisfied_by: Optional[Dict[str, List[str]]] = None,
    summary: str = "",
):
    """Register a tool function ``fn(ctx, args) -> ToolResult``."""

    def decorator(fn: Callable[[ToolContext, Any], ToolResult]):
        if name in _REGISTRY:
            raise ValueError(f"Duplicate agent tool: {name}")
        _REGISTRY[name] = ToolSpec(
            name=name,
            description=description,
            domain=domain,
            risk=risk,
            args_model=args,
            fn=fn,
            required=list(required or []),
            fields=dict(fields or {}),
            satisfied_by=dict(satisfied_by or {}),
            summary=summary or description.split(".")[0],
        )
        return fn

    return decorator


def load_all_tools() -> None:
    """Import every tool module so decorators run. Idempotent."""
    from agents.tools import crm_read, crm_write, analysis, interaction  # noqa: F401


def get_tool(name: str) -> Optional[ToolSpec]:
    load_all_tools()
    return _REGISTRY.get(name)


def all_tools() -> List[ToolSpec]:
    load_all_tools()
    return list(_REGISTRY.values())


def openai_tool_schemas(domains: Optional[List[str]] = None) -> List[Dict[str, Any]]:
    return [
        t.openai_schema() for t in all_tools() if not domains or t.domain in domains
    ]


def capabilities() -> Dict[str, Any]:
    """Registry metadata for ``GET /api/ai-agents/capabilities`` (drives the UI side panel)."""
    domains: Dict[str, List[Dict[str, Any]]] = {}
    for t in all_tools():
        domains.setdefault(t.domain, []).append(
            {"name": t.name, "risk": t.risk, "summary": t.summary}
        )
    return {
        "domains": [{"domain": d, "tools": tools} for d, tools in domains.items()],
        "tool_count": len(_REGISTRY),
    }


def validate_args(
    spec: ToolSpec, raw: Dict[str, Any]
) -> tuple[Optional[BaseModel], Optional[str]]:
    """Validate arguments; returns (model, error_message)."""
    try:
        return spec.validate(raw), None
    except ValidationError as exc:
        msgs = []
        for err in exc.errors():
            loc = ".".join(str(p) for p in err.get("loc", ()))
            msgs.append(f"{loc}: {err.get('msg')}")
        return None, "Invalid arguments - " + "; ".join(msgs)
