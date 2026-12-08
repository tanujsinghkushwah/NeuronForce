# AI Agent Architecture

## Flow

```
Next.js chat ──POST /api/ai-agents/threads/{id}/messages (SSE)──► FastAPI (auth, thread ownership)
                                   │
        LangGraph StateGraph, checkpointed in SQLite (thread_id = conversation id)
        START → agent ──tool calls──► tools ──writes/questions──► gate ──► agent
                  └─ no tool calls ──► END (answer streamed token by token)
```

* **agent**: chat model with every registry tool bound (OpenRouter, model set by `AGENT_MODEL`). Reports real token usage.
* **tools**: runs read and analysis tools at once (capped, compact results with totals). Defers anything with side effects.
* **gate**: the only node that interrupts. In order: (1) questions (`ask_user`, ambiguous matches), (2) missing required values of write tools, (3) one approval card for the batch, (4) execution after the last interrupt. A resumed node re-runs from its first line, so nothing with side effects happens before an interrupt.

## Tool registry (`agents/tools/registry.py`)

A capability is one function with `@agent_tool(name, domain, risk, args=PydanticModel, required=[...])`:

* `risk`: `read` (auto-runs), `write` or `external` (always needs approval).
* The registry generates the LLM tool schemas, `GET /api/ai-agents/capabilities` (drives the UI panel) and the missing-value logic.
* Tools receive the request's DB session and user through `ToolContext`; they never create sessions.
* Write tools never invent values. Required ones (e.g. a deal's company, value and stage) are collected from the user.

## Asking for missing information

`resolvers.resolve_missing()` builds ONE `InputRequest` for everything missing, with options from real data: deal stages, matching contacts (with company/email), free calendar slots, recent companies, value presets. A unique `*_query` hint ("Sarah Chen") resolves silently; several matches become a pick-list. The agent can also call `ask_user` for vague requests ("follow up" → email / meeting / task). Answers resume the graph, so the user never retypes the request.

## Streaming protocol (SSE)

`thread` · `token` · `step` (running → done, real latency) · `input_required` · `approval_required` · `message_done` · `telemetry` · `error`.
Resume with `POST /threads/{id}/resume` (`answers`, `decisions` or `cancel`). `GET /threads/{id}` rebuilds the conversation, its steps and any waiting question from the checkpoint, so a reload loses nothing.

## Safety

* Reads run automatically; writes and emails need approval, shown as a diff / payload / editable email.
* Email goes through the existing service (Resend or SMTP) and is logged on the contact's timeline.
* A tool-call budget per turn (`AGENT_MAX_TOOL_CALLS`) and a graph recursion limit stop runaway loops.
* Threads are owned by the caller. `AGENT_REQUIRE_AUTH` (default on outside development) enforces login.
* If the model is unreachable the API returns an explicit error event; there is no simulated fallback.

## Evals

`python -m agents.evals.runner [--live]`, 29 scenarios on an isolated seeded DB with email mocked.
