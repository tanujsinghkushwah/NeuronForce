"""
Generates the two deep-dive HLD diagrams (dark theme) as SVG, then renders PNGs through headless Chrome:

    docs/hld_agentic_system.svg  -> docs/images/hld_agentic_system.png
    docs/hld_backend_system.svg  -> docs/images/hld_backend_system.png

The one-page overview (docs/hld_system_architecture.svg) is hand-written and not produced here.
Run:  python3 docs/generate_hld_diagrams.py
(Supersedes generate_hld_assets.py, whose content describes the removed planner/subagent design.)
"""

import subprocess
from html import escape
from pathlib import Path

DOCS = Path(__file__).resolve().parent
IMAGES = DOCS / "images"
CHROME = "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome"
W, H = 2800, 1750

C = {
    "blue": "#38BDF8", "green": "#34D399", "violet": "#A78BFA", "orange": "#FB923C",
    "pink": "#F472B6", "yellow": "#FACC15", "red": "#F87171", "slate": "#94A3B8",
}
BG, PANEL, CARD, TXT, SUB = "#070B14", "#0B1220", "#111A2E", "#F1F5F9", "#A8B5C8"


class Svg:
    def __init__(self):
        self.o = []

    def add(self, s):
        self.o.append(s)

    def text(self, x, y, s, size=17, fill=SUB, weight=400, anchor="start", mono=False):
        fam = "ui-monospace, Menlo, monospace" if mono else "inherit"
        self.add(
            f'<text x="{x}" y="{y}" font-size="{size}" fill="{fill}" font-weight="{weight}" '
            f'text-anchor="{anchor}" font-family="{fam}">{escape(s)}</text>'
        )

    def panel(self, x, y, w, h, title, color):
        self.add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="22" fill="{PANEL}" stroke="{color}" stroke-opacity=".55" stroke-width="2"/>')
        self.text(x + 24, y + 27, title, 17, color, 800)

    def card(self, x, y, w, h, title, lines, color, badge=None, tsize=21, lsize=17):
        if lines:
            h = max(h, 66 + 25 * (len(lines) - 1) + 28)
        self.add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="14" fill="{CARD}" stroke="{color}" stroke-width="2"/>')
        self.text(x + 20, y + 33, title, tsize, color, 700)
        for i, ln in enumerate(lines):
            self.text(x + 20, y + 66 + i * 25, ln, lsize, SUB)
        if badge:
            bw = 14 + 10.5 * len(badge)
            self.add(f'<rect x="{x + w - bw - 14}" y="{y - 12}" width="{bw}" height="24" rx="12" fill="{color}"/>')
            self.text(x + w - bw / 2 - 14, y + 5, badge, 13, "#0B1220", 800, "middle")

    def node(self, x, y, w, h, title, sub, color):
        self.add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="16" fill="{color}" fill-opacity=".14" stroke="{color}" stroke-width="3"/>')
        self.text(x + w / 2, y + 38, title, 26, TXT, 800, "middle")
        self.text(x + w / 2, y + 66, sub, 16, SUB, 400, "middle")

    def pill(self, x, y, w, h, label, color):
        self.add(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="{h/2}" fill="none" stroke="{color}" stroke-width="2.5"/>')
        self.text(x + w / 2, y + h / 2 + 6, label, 18, color, 700, "middle")

    def arrow(self, d, color="#CBD5E1", dash=False):
        da = ' stroke-dasharray="8 6"' if dash else ""
        self.add(f'<path d="{d}" fill="none" stroke="{color}" stroke-width="2.6"{da} marker-end="url(#a)"/>')

    def label(self, x, y, s, color="#CBD5E1", anchor="start"):
        self.add(f'<text x="{x}" y="{y}" font-size="16" font-weight="700" fill="{color}" text-anchor="{anchor}" stroke="{PANEL}" stroke-width="5" paint-order="stroke">{escape(s)}</text>')

    def header(self, title, accent, subtitle, chips):
        self.add(f'<rect x="40" y="28" width="{W-80}" height="112" rx="22" fill="{PANEL}" stroke="{accent}" stroke-width="2.5"/>')
        self.add(f'<text x="76" y="86" font-size="40" font-weight="800" fill="{TXT}">{escape(title[0])} <tspan fill="{accent}">{escape(title[1])}</tspan></text>')
        self.text(76, 120, subtitle, 19, SUB)
        x = W - 76
        for label, col in reversed(chips):
            bw = 30 + 11.2 * len(label)
            x -= bw
            self.add(f'<rect x="{x}" y="62" width="{bw}" height="38" rx="19" fill="none" stroke="{col}" stroke-width="2"/>')
            self.text(x + bw / 2, 87, label, 15, col, 800, "middle")
            x -= 16

    def render(self, name):
        body = "\n".join(self.o)
        svg = f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" font-family="-apple-system, 'Segoe UI', Helvetica, Arial, sans-serif">
<defs><marker id="a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="9" markerHeight="9" orient="auto"><path d="M0,0 L10,5 L0,10 z" fill="#CBD5E1"/></marker></defs>
<rect width="{W}" height="{H}" fill="{BG}"/>
{body}
</svg>'''
        (DOCS / f"{name}.svg").write_text(svg)
        subprocess.run(
            [CHROME, "--headless=new", "--disable-gpu", "--hide-scrollbars", "--force-device-scale-factor=2",
             f"--window-size={W},{H}", f"--screenshot={IMAGES / (name + '.png')}", f"file://{DOCS / (name + '.svg')}"],
            check=True, capture_output=True,
        )


# =====================================================================================================
# 1. AGENTIC SYSTEM
# =====================================================================================================
def agentic():
    s = Svg()
    s.header(("NeuronForce", "Agentic System"), C["violet"],
             "Tool-calling LangGraph agent · human approval for every write · checkpointed, resumable conversations · streamed over SSE",
             [("LANGGRAPH · agent → tools → gate", C["violet"]), ("32 TYPED TOOLS", C["blue"]), ("30/30 EVAL SCENARIOS", C["green"])])

    # ---------------- column A: client + API ----------------
    s.panel(40, 170, 600, 1540, "01 / CLIENT & API LAYER", C["pink"])
    s.card(60, 205, 560, 175, "Agent Chat Studio (Next.js)", [
        "Chat UI driven by the useAgentThread reducer",
        "Renders: steps timeline, result cards, question",
        "forms with choices, approval cards (editable)",
        "Thread id kept in localStorage → restore on reload",
    ], C["blue"])
    s.card(60, 400, 560, 175, "SSE client (agentStream.ts)", [
        "POST-based SSE: fetch + stream reader",
        "(EventSource cannot send a body or auth header)",
        "Events: thread · step · token · input_required",
        "approval_required · telemetry · message_done · error",
    ], C["blue"])
    s.card(60, 595, 560, 205, "Agent API (FastAPI router)", [
        "POST /threads            create conversation",
        "GET  /threads/{id}       history + pending card",
        "POST /threads/{id}/messages   new turn (SSE)",
        "POST /threads/{id}/resume     answer / approve (SSE)",
        "GET  /capabilities       tool registry for the UI",
    ], C["green"])
    s.card(60, 820, 560, 255, "_run_stream — one turn", [
        "1. Own DB session (request session closes on stream)",
        "2. Repair dangling tool calls from abandoned turns",
        "3. Set title / preview / turn count, emit thread",
        "4. Build ToolContext(db, user), iterate stream_turn",
        "5. Frame every event as Server-Sent Event",
        "6. Persist AIAgentTask row (cost, latency)",
    ], C["green"])
    s.card(60, 1095, 560, 175, "Auth & isolation", [
        "Optional JWT; AGENT_REQUIRE_AUTH makes it mandatory",
        "Threads scoped by owner_key (user:<id> | anonymous)",
        "Other users' threads return 404, never 403",
    ], C["orange"])
    s.card(60, 1290, 560, 195, "Why interrupt → resume (design)", [
        "A stream ends at every question / approval",
        "State lives in the checkpoint, not in the connection",
        "Resume = new POST → Command(resume=...) → continues",
        "Survives tab close, reload and server restart",
    ], C["violet"])
    s.card(60, 1505, 560, 185, "Non-streaming wrapper", [
        "POST /chat runs the same turn to its first stopping",
        "point and returns reply, steps, telemetry, pending",
        "Used by scripts and integrations",
    ], C["slate"])

    # ---------------- column B: graph ----------------
    s.panel(670, 170, 1400, 1540, "02 / LANGGRAPH ORCHESTRATOR  (agents/orchestrator/graph.py)", C["violet"])
    s.pill(1315, 205, 130, 40, "START", C["slate"])
    s.node(1235, 290, 290, 90, "agent", "LLM · picks tools · answers", C["violet"])
    s.node(1235, 450, 290, 90, "tools", "read tools run · loops back", C["blue"])
    s.node(1235, 610, 290, 100, "gate", "human-in-the-loop", C["orange"])
    s.pill(1680, 315, 110, 40, "END", C["slate"])
    s.arrow("M1380,245 L1380,290")
    s.arrow("M1380,380 L1380,450")
    s.label(1392, 420, "tool calls")
    s.arrow("M1380,540 L1380,610")
    s.label(1392, 580, "writes · questions")
    s.arrow("M1235,495 L1195,495 L1195,350 L1235,350", C["blue"])
    s.arrow("M1525,660 L1575,660 L1575,350 L1525,350", C["orange"])
    s.label(1585, 505, "answers /", C["orange"])
    s.label(1585, 526, "tool results", C["orange"])
    s.arrow("M1525,322 L1680,335")
    s.label(1600, 310, "no tool calls", "#CBD5E1")

    # node details on the left of the graph
    s.card(695, 285, 470, 165, "agent", [
        "System prompt: user, role, today, focus entities",
        "Last 40 messages, cut at a human turn",
        "Binds all tool schemas; streams tokens",
        "Records tokens + cost per LLM call",
    ], C["violet"], lsize=16)
    s.card(695, 470, 470, 150, "tools", [
        "Read tools: validate → run in thread → compact JSON",
        "Write / external: deferred to gate, never run here",
        "Budget: 12 tool calls per turn",
        "Gap fill: model re-reads chat before asking user",
    ], C["blue"], lsize=16)
    s.card(695, 640, 470, 150, "gate", [
        "1 ask   ask_user / ambiguity → input_required",
        "2 fill  missing required fields, with choices",
        "3 approve  one card for all pending actions",
        "4 act   approved only: DB writes, then email",
    ], C["orange"], lsize=16)

    # right notes
    s.card(1680, 440, 365, 120, "Risk levels", [
        "read      auto-run",
        "write     needs approval",
        "external  approval, runs last",
    ], C["blue"], lsize=16)
    s.card(1680, 600, 365, 120, "Interrupt rule", [
        "Only gate pauses. A resumed node",
        "re-runs from line 1, so side effects",
        "sit after the final interrupt.",
    ], C["orange"], lsize=16)

    # state + memory
    s.card(695, 820, 665, 265, "AgentState (checkpointed every step)", [
        "messages          full conversation (add_messages)",
        "active_entities   last deal/contact/ticket + 8 recent",
        "pending           calls deferred to the gate",
        "steps             append-only UI + telemetry log",
        "usage             tokens, cost, LLM calls (per turn)",
        "turn · turn_calls · fill_tried   per-turn counters",
    ], C["violet"])
    s.card(1380, 820, 665, 265, "Memory & context resolution", [
        "'it', 'this deal', 'her' resolve via focus entities",
        "injected into the system prompt each call",
        "'try again' works: the model re-reads the whole",
        "thread and re-fills write args from earlier turns",
        "History for the UI is rebuilt from the checkpoint",
        "(no separate message table to keep in sync)",
    ], C["violet"])

    # sequence strip
    s.text(695, 1135, "WORKED EXAMPLE — “Email Sarah about the renewal”", 17, C["yellow"], 800)
    steps = [
        ("1  agent", "calls send_email;\nrecipient unknown", C["violet"]),
        ("2  tools", "write → deferred\nto the gate", C["blue"]),
        ("3  gate", "input_required:\npick recipient", C["orange"]),
        ("4  resume", "user answers;\nstream restarts", C["pink"]),
        ("5  gate", "approval card\nwith email preview", C["orange"]),
        ("6  resume", "user approves\n(may edit text)", C["pink"]),
        ("7  act + answer", "send, log activity,\nstream the reply", C["green"]),
    ]
    bw, gap, x0, y0 = 178, 16, 695, 1150
    for i, (t, sub, col) in enumerate(steps):
        x = x0 + i * (bw + gap)
        s.add(f'<rect x="{x}" y="{y0}" width="{bw}" height="118" rx="12" fill="{CARD}" stroke="{col}" stroke-width="2"/>')
        s.text(x + 14, y0 + 30, t, 18, col, 800)
        for j, ln in enumerate(sub.split("\n")):
            s.text(x + 14, y0 + 62 + j * 23, ln, 15, SUB)
        if i < len(steps) - 1:
            s.arrow(f"M{x + bw},{y0 + 59} L{x + bw + gap},{y0 + 59}")

    s.card(695, 1305, 665, 225, "Guardrails", [
        "Recursion limit 40 → 'too many steps' error event",
        "Tool budget 12/turn; unknown tools rejected",
        "Declined action → 'do not retry' result to the model",
        "Tool exception → rollback, failed result, turn lives on",
        "LLM unreachable → explicit llm_unavailable error",
    ], C["red"])
    s.card(1380, 1305, 665, 225, "Telemetry per turn", [
        "model · input/output tokens · LLM calls",
        "cost (provider-reported, else price estimate)",
        "tool-call count · latency (wall vs step sum)",
        "→ streamed as 'telemetry', stored as AIAgentTask",
        "→ feeds the Task Execution Log in the UI",
    ], C["green"])
    s.card(695, 1550, 1350, 130, "Studio / debugging", [
        "langgraph.json exposes ORCHESTRATOR_GRAPH to LangGraph Studio (langgraph dev, PYTHONPATH=backend:.) —",
        "the API builds its own graph instance with a SQLite checkpointer; tests swap in an in-memory saver and a scripted model.",
    ], C["slate"])

    # ---------------- column C: tools / infra ----------------
    s.panel(2100, 170, 660, 1540, "03 / TOOLS, MODELS & QUALITY", C["green"])
    s.card(2120, 205, 620, 560, "Typed tool registry — 32 tools, 10 domains", [], C["green"])
    rows = [
        ("search", "search_entities", "r"),
        ("deals", "query · get · pipeline_summary · create · update", "rr rw w"),
        ("contacts", "query · get · create · update", ""),
        ("calendar", "list_events · schedule · update · cancel", ""),
        ("service", "query_tickets · get · update · add_reply", ""),
        ("activity", "timeline · query_tasks · create_task · log", ""),
        ("campaigns", "query · draft_campaign · create_campaign", ""),
        ("email", "draft_email · send_email (external)", ""),
        ("analysis", "score_lead · deal_risk · churn · meeting_summary", ""),
        ("interaction", "ask_user (structured question to the user)", ""),
    ]
    for i, (dom, tl, _) in enumerate(rows):
        y = 275 + i * 44
        s.text(2140, y, dom, 17, C["green"], 700)
        s.text(2260, y, tl, 15, SUB)
    s.text(2140, 725, "Each tool = Pydantic args + risk + required fields; one decorator", 15, TXT)
    s.text(2140, 748, "generates LLM schema, /capabilities and the approval preview.", 15, TXT)

    s.card(2120, 785, 620, 165, "LLM via OpenRouter", [
        "ChatOpenAI → OpenRouter (OpenAI-compatible API)",
        "Default google/gemini-2.5-flash-lite, AGENT_MODEL to override",
        "temp 0.2 · 60 s timeout · 1 retry · client cached per loop",
        "Tests inject a scripted fake model (no network)",
    ], C["violet"], lsize=16)
    s.card(2120, 970, 620, 190, "Persistence", [
        "CRM DB (SQLAlchemy): contacts, deals, tickets, events,",
        "  campaigns, activities, AgentThread, AIAgentTask",
        "Checkpoint DB (AsyncSqliteSaver): agent_checkpoints.db",
        "  full conversation state per thread_id",
        "Writes commit per approved tool; failures roll back alone",
    ], C["orange"], lsize=16)
    s.card(2120, 1180, 620, 125, "Outbound email (external tool)", [
        "Gmail SMTP → Resend API fallback; every send is",
        "also logged as a CRM Activity on the contact",
    ], C["pink"], lsize=16)
    s.card(2120, 1325, 620, 215, "Evaluation harness (agents/evals)", [
        "30 scenarios · 30/30 pass in scripted mode (CI)",
        "read 8 · write 9 · email 4 · analysis 4 · memory 2",
        "robustness 2 · clarify 1",
        "Fresh seeded SQLite per run, email mocked",
        "--live: real model, same expectations on tool choice",
    ], C["green"], badge="CI GATE", lsize=16)
    s.card(2120, 1560, 620, 130, "Not in this design (by choice)", [
        "No planner / sub-agent layer: one model, one tool loop",
        "No regex intent routing: the model decides, gate protects",
    ], C["slate"], lsize=16)

    # cross-column arrows
    s.arrow("M620,700 L670,700", C["green"])
    s.render("hld_agentic_system")


# =====================================================================================================
# 2. BACKEND SYSTEM
# =====================================================================================================
def backend():
    s = Svg()
    s.header(("NeuronForce", "Backend System"), C["green"],
             "FastAPI modular monolith · SQLAlchemy ORM · Google OAuth + JWT · in-process AI agent · Docker / Caddy / Render deployment",
             [("MODULAR MONOLITH", C["green"]), ("12 ROUTERS", C["blue"]), ("17 TEST MODULES", C["yellow"])])

    # ---------------- column A: edge ----------------
    s.panel(40, 170, 600, 1540, "01 / EDGE & DEPLOYMENT", C["blue"])
    s.card(60, 205, 560, 200, "Browser → Next.js 16", [
        "App Router UI; API base from NEXT_PUBLIC_API_URL",
        "Docker build sets it to /api (same-origin via proxy)",
        "JWT kept client-side, sent as Bearer token",
    ], C["blue"])
    s.card(60, 430, 560, 255, "Caddy reverse proxy", [
        "gzip / zstd compression, automatic TLS with a domain",
        "/api/*, /docs*, /openapi.json  →  backend:8000",
        "everything else               →  frontend:3000",
        "One public origin: no CORS surface in production",
    ], C["yellow"])
    s.card(60, 710, 560, 215, "Docker Compose (local / VM)", [
        "services: backend · frontend · caddy",
        "backend mounts neuronforce.db as a volume",
        "healthcheck: GET /api/health every 30 s",
        "backend runs uvicorn app.main:app on :8000",
    ], C["green"])
    s.card(60, 950, 560, 215, "Render Blueprint (hosted demo)", [
        "Free-tier Docker web service, healthcheck /api/health",
        "BACKEND_URL / FRONTEND_URL / CORS_ORIGINS set",
        "Secrets (Google, OpenRouter) live in the dashboard",
        "Sleeps when idle; wakes on first request",
    ], C["green"])
    s.card(60, 1190, 560, 195, "Cloudflare quick tunnel (demo)", [
        "start_tunnel.sh exposes the local stack over HTTPS",
        "CORS allows *.trycloudflare.com via regex",
        "No router port-forwarding needed",
    ], C["orange"])
    s.card(60, 1410, 560, 280, "Environment-driven config", [
        "One Settings class reads env / backend/.env",
        "DATABASE_URL · JWT_* · GOOGLE_* · CORS_ORIGINS",
        "OPENROUTER_* · AGENT_* (model, tool budget, auth)",
        "SMTP_* · RESEND_API_KEY",
        "No config in code paths; same image everywhere",
    ], C["slate"])

    # ---------------- column B: app ----------------
    s.panel(670, 170, 1400, 1540, "02 / FASTAPI MODULAR MONOLITH  (backend/app/)", C["green"])
    s.card(695, 205, 1350, 120, "Request pipeline", [
        "CORSMiddleware (env allowlist + trycloudflare regex)  →  router  →  Depends(get_db) session  →  Depends(get_current_user) JWT check",
        "Agent routes use an optional-user dependency; AGENT_REQUIRE_AUTH decides whether anonymous use is allowed",
    ], C["blue"], lsize=16)

    s.text(695, 362, "12 DOMAIN ROUTERS (app/routers)", 17, C["yellow"], 800)
    routers = [
        ("/api/contacts", "Contacts & leads", C["blue"]), ("/api/deals", "Pipeline & stages", C["green"]),
        ("/api/activities", "Timeline & tasks", C["orange"]), ("/api/calendar", "Events & meetings", C["violet"]),
        ("/api/ai-agents", "Agent threads · SSE · task log", C["pink"]), ("/api/campaigns", "Multi-channel campaigns", C["green"]),
        ("/api/tickets", "Service tickets", C["red"]), ("/api/analytics", "Reports & BI", C["violet"]),
        ("/api/search", "Global omnisearch", C["yellow"]), ("/api/dashboard", "Executive KPIs", C["blue"]),
        ("/api/auth", "Google OAuth · JWT · sessions", C["pink"]), ("/api/settings", "App & AI settings", C["slate"]),
    ]
    cw, ch, gx, gy = 322, 72, 20, 14
    for i, (p, d, col) in enumerate(routers):
        x, y = 695 + (i % 4) * (cw + gx), 378 + (i // 4) * (ch + gy)
        s.add(f'<rect x="{x}" y="{y}" width="{cw}" height="{ch}" rx="10" fill="{CARD}" stroke="{col}" stroke-width="2"/>')
        s.text(x + 16, y + 30, p, 18, col, 700, mono=True)
        s.text(x + 16, y + 56, d, 15, SUB)

    s.text(695, 668, "SERVICES & SUBSYSTEMS", 17, C["yellow"], 800)
    s.card(695, 685, 435, 260, "Authentication", [
        "Google OAuth 2.0: login → callback → JWT",
        "POST /auth/google for ID-token sign-in",
        "Demo accounts for evaluators (no setup)",
        "JWT HS256; UserSession + OAuthAccount rows",
        "/auth/logout revokes the session",
    ], C["pink"], lsize=16)
    s.card(1150, 685, 435, 260, "AI agent runtime (in-process)", [
        "ai_agents router imports the agents package",
        "LangGraph graph + tool registry run in the API",
        "SSE streaming, checkpoints in SQLite",
        "Tools reuse the same SQLAlchemy models",
        "Full detail: hld_agentic_system.png",
    ], C["violet"], lsize=16)
    s.card(1605, 685, 440, 260, "Email service", [
        "1. Gmail / SMTP (any recipient)",
        "2. Resend API fallback",
        "3. Demo mode: log only",
        "Every send is saved as an Activity on the",
        "contact, regardless of transport",
    ], C["orange"], lsize=16)
    s.card(695, 965, 665, 170, "Legacy one-shot AI tasks (/tasks)", [
        "run_ai_task: lead scoring, summaries, drafts via OpenRouter",
        "Falls back to deterministic simulation with no API key",
        "Separate from the conversational agent; logged as AIAgentTask",
    ], C["slate"], lsize=16)
    s.card(1380, 965, 665, 170, "Startup lifespan", [
        "Base.metadata.create_all creates missing tables",
        "seed_database fills demo contacts, deals, tickets, events",
        "Idempotent: safe on every boot",
    ], C["green"], lsize=16)

    s.card(695, 1160, 1350, 195, "SQLAlchemy ORM models (app/models)", [], C["blue"])
    models = [
        ("Contact", "people & leads"), ("Deal", "stage · value"), ("Activity", "email · note · task"),
        ("CalendarEvent", "meetings"), ("Campaign", "outreach"), ("Ticket", "service cases"),
        ("User", "accounts"), ("UserSession", "JWT sessions"), ("OAuthAccount", "Google link"),
        ("AIAgentTask", "agent telemetry"), ("AgentThread", "chat metadata"),
    ]
    mw = 114
    for i, (m, d) in enumerate(models):
        x = 722 + i * (mw + 5)
        s.add(f'<rect x="{x}" y="1218" width="{mw}" height="105" rx="10" fill="#0B1220" stroke="#27405f" stroke-width="1.5"/>')
        s.text(x + mw / 2, 1250, m, 14, TXT, 700, "middle")
        s.text(x + mw / 2, 1275, d, 12, SUB, 400, "middle")

    s.card(695, 1380, 665, 310, "Design decisions", [
        "Modular monolith, not microservices:",
        "  'Closed Won' touches deal, contact, activity and",
        "  forecast atomically: one process, one transaction",
        "Relational store: consistency over availability for",
        "  pipeline money; no dirty reads between reps",
        "Pydantic schemas on every boundary",
        "Agent writes go through the same models + commit",
    ], C["yellow"], lsize=16)
    s.card(1380, 1380, 665, 310, "Quality & testing", [
        "17 pytest modules against an isolated test database",
        "Routers: contacts, deals, tickets, calendar, campaigns,",
        "  search, auth, BI reports, health & dashboard",
        "Agent: tool tests, graph tests, API tests",
        "30-scenario eval suite with a scripted model:",
        "  deterministic, offline, runs in CI",
        "Live-model mode re-checks tool choices on demand",
    ], C["green"], lsize=16)

    # ---------------- column C: storage + roadmap ----------------
    s.panel(2100, 170, 660, 1540, "03 / STORAGE & SCALE ROADMAP", C["orange"])
    s.card(2120, 205, 620, 250, "Relational storage", [
        "Default: SQLite file (zero-setup, demo friendly)",
        "DATABASE_URL accepts any SQLAlchemy URL, e.g. Postgres",
        "Foreign keys + cascades keep records consistent",
        "Separate agent_checkpoints.db for conversation state",
        "Sessions are request-scoped (get_db) or per-stream",
    ], C["orange"], lsize=16)
    s.card(2120, 475, 620, 175, "Security today", [
        "JWT bearer auth, per-user thread isolation",
        "CORS allowlist from env; secrets only via env",
        "Writes by the agent need explicit human approval",
    ], C["red"], lsize=16)
    s.text(2125, 695, "SCALE-OUT ROADMAP (planned, not built)", 17, C["yellow"], 800)
    road = [
        ("1  Postgres + pooler", "Move off SQLite; PgBouncer for many connections"),
        ("2  Read replicas", "Route analytics and search reads off the primary"),
        ("3  Redis", "Cache dashboard KPIs; rate-limit AI endpoints"),
        ("4  Background workers", "Batch AI jobs (e.g. scoring thousands of leads)"),
        ("5  Multi-tenancy", "tenant_id + row-level security in Postgres"),
        ("6  Move SSE state out", "Shared checkpointer so any replica can resume"),
    ]
    for i, (t, d) in enumerate(road):
        y = 715 + i * 100
        s.add(f'<rect x="2120" y="{y}" width="620" height="86" rx="12" fill="{CARD}" stroke="#7a5a2a" stroke-width="1.5"/>')
        s.add(f'<rect x="2120" y="{y}" width="6" height="86" rx="3" fill="{C["orange"]}"/>')
        s.text(2144, y + 33, t, 19, TXT, 700)
        s.text(2144, y + 61, d, 16, SUB)
    s.card(2120, 1330, 620, 190, "Operational notes", [
        "Free-tier hosting sleeps when idle (cold start)",
        "SQLite is single-writer: fine for demo, not for scale",
        "In-process agent shares the API's CPU and event loop",
    ], C["slate"], lsize=16)
    s.card(2120, 1540, 620, 150, "Observability today", [
        "Per-turn AI cost, latency and token usage in the",
        "Task Execution Log; /api/health for liveness",
    ], C["green"], lsize=16)

    s.arrow("M620,330 L670,330", C["blue"])
    s.render("hld_backend_system")


if __name__ == "__main__":
    IMAGES.mkdir(exist_ok=True)
    agentic()
    backend()
    print("done")
