"""
``ask_user``: lets the agent ask the user to choose between options / supply missing values.

The tool itself only builds an :class:`InputRequest`; the graph's gate node turns it into a
LangGraph ``interrupt`` and feeds the user's answers back to the model as the tool result.
"""

from __future__ import annotations

from typing import Any, List, Optional

from pydantic import BaseModel, Field

from agents.tools.registry import (
    InputField,
    InputOption,
    InputRequest,
    ToolContext,
    ToolResult,
    agent_tool,
)

VALID_KINDS = {"choice", "multi_choice", "entity", "date", "datetime", "number", "text"}


class AskUserField(BaseModel):
    key: str = Field(
        description="Machine key for the answer, e.g. 'contact_id' or 'action'."
    )
    label: str = Field(description="Short label shown to the user.")
    kind: str = Field(
        default="choice",
        description="choice | multi_choice | entity | date | datetime | number | text",
    )
    options: List[InputOption] = Field(
        default_factory=list,
        description="Choices as {value, label, description}. Provide 2-5 specific options when possible.",
    )
    suggested: Optional[str] = Field(
        default=None, description="Pre-selected value, if one is likely."
    )


class AskUserArgs(BaseModel):
    question: str = Field(description="One short question for the user.")
    fields: List[AskUserField] = Field(
        description="1-4 things to collect, each with concrete options."
    )
    allow_free_text: bool = Field(
        default=True, description="Let the user type something else."
    )


@agent_tool(
    name="ask_user",
    domain="interaction",
    risk="read",
    args=AskUserArgs,
    description=(
        "Ask the user to pick between options or provide missing details INSTEAD of guessing or asking an "
        "open-ended question in prose. Use when a request is ambiguous (several matching records, several "
        "possible interpretations such as 'follow up' = email/meeting/task) or when a required detail is "
        "unknown. Always include concrete options. Never invent values."
    ),
    summary="Ask the user to choose between options",
)
def ask_user(ctx: ToolContext, args: AskUserArgs) -> ToolResult:
    fields = []
    for f in args.fields:
        kind: Any = f.kind if f.kind in VALID_KINDS else "choice"
        options, suggested = f.options, f.suggested
        if kind == "datetime" and not options:
            # The model cannot see the calendar: offer the next genuinely free slots.
            from agents.tools.resolvers import free_slots

            slots = free_slots(ctx)
            options = [
                InputOption(
                    value=s.isoformat(timespec="minutes"),
                    label=s.strftime("%a %b %d, %I:%M %p"),
                    description="Free on your calendar",
                )
                for s in slots
            ]
            suggested = suggested or (options[0].value if options else None)
        fields.append(
            InputField(
                key=f.key,
                label=f.label,
                kind=kind,
                options=options,
                suggested=suggested,
            )
        )
    return ToolResult(
        summary="Waiting for the user's answer",
        needs_input=InputRequest(
            question=args.question, fields=fields, allow_free_text=args.allow_free_text
        ),
    )
