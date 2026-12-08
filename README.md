# NeuronForce — AI-Native CRM Platform

> **A next-generation, AI-agent-powered CRM platform designed as an intelligent, transparent alternative to Salesforce.** Built on modern architecture principles with sub-100ms response times, a LangGraph tool-calling agent, human approval before every change, and real cost & latency telemetry on every turn.

---

## ⚡ Why NeuronForce?

Traditional enterprise CRMs like Salesforce are **slow, monolithic, and rigid**. While tools like Agentforce introduce generative AI, they operate as opaque black boxes with high seat licenses and hidden token costs, latencies, and reasoning steps.

**NeuronForce** re-architects the CRM platform from first principles:

1. **Tool-Calling CRM Agent**: A LangGraph agent over a typed tool registry (32 tools across deals, contacts, calendar, tickets, activity, campaigns, email and analysis). It answers open-ended questions with precise queries, asks for missing details with clickable choices, shows every change for approval, and keeps persistent multi-turn memory.
2. **Real Telemetry, Live Steps**: Responses stream over SSE. Every model call and tool call appears live with its real latency, tokens and cost; nothing is simulated or hardcoded.
3. **Sub-100ms Performance**: Decoupled ASGI modular architecture (FastAPI + Next.js 16 App Router) eliminating legacy CRM interface bloat.
4. **Pragmatic Automation Boundary**: Strict ACID transactional guarantees for financial deals and contact records, paired with probabilistic LLMs for sales outreach, churn prediction, and scheduling.

---

## 🏗️ Repository Architecture

```
neuronforce/
├── agents/                     # Tool-calling agent (LangGraph)
│   ├── tools/                  # Typed tool registry: registry.py, crm_read.py, crm_write.py, analysis.py, interaction.py (ask_user), resolvers.py (choices for missing values)
│   ├── orchestrator/           # graph.py (agent → tools → gate), approvals.py, stream.py (SSE events), runtime.py (SQLite checkpointer), prompts.py
│   ├── subagents/llm_client.py # JSON-mode LLM helper used by the analysis tools
│   └── evals/                  # 29-scenario eval suite: scripted (CI) and --live modes, isolated seeded DB
├── backend/                    # FastAPI Modular ASGI Backend
│   ├── app/
│   │   ├── routers/            # 12 modular REST routers (Contacts, Deals, AI Agents, Search, Campaigns, etc.)
│   │   ├── models/             # SQLAlchemy 2.0 relational models (PostgreSQL / SQLite)
│   │   ├── services/           # Outbound email (Resend API + SMTP fallback) & auth services
│   │   ├── auth.py             # Google OAuth 2.0 PKCE & JWT token management
│   │   └── config.py           # Centralized typed application settings
│   ├── scripts/seed_data.py    # Autonomous realistic enterprise CRM seed engine
│   └── tests/                  # Pytest test suite (63 unit & integration tests)
├── frontend/                   # Next.js 16 (React 19) + Tailwind CSS 4
│   ├── src/app/                # App Router: Dashboard, AI Agents Studio, Contacts, Deals, Campaigns, Tickets, Calendar, Analytics
│   ├── src/components/         # Glassmorphic UI Shell, AI Workflow Visualizer, Global Omnisearch, Calendar Grid
│   └── src/lib/api.ts          # Centralized typed API client
├── docs/                       # Architectural Reference & System Design
│   └── SYSTEM_DESIGN_DECISIONS.md # 30 deep-dive architectural decisions & trade-offs
├── docker-compose.yml          # Multi-container production deployment stack
├── start_tunnel.sh             # 1-Click live public demo launcher (Cloudflare Tunnel)
└── README.md
```

---

## 📸 Product Tour & Screenshots

### 1. Revenue & Intelligence Dashboard
> Sub-100ms pipeline velocity, real-time closed revenue trajectories, and deterministic vs. AI agent workload distribution.

![NeuronForce Sales & AI Telemetry Dashboard](docs/images/dashboard.png)

### 2. AI Assistant Studio
> Streaming conversational copilot. The right-hand panel shows the agent's real steps as they happen (model calls, tool calls, approvals) with latency, tokens and cost.

![AI Assistant Studio (screenshot from the previous version)](docs/images/ai_agents_studio.png)

### 3. Interactive Deals Pipeline & Kanban Funnel
> Multi-stage opportunity funnel with AI-calibrated win probabilities, weighted revenue forecasting, and drag-and-drop stage updates.

![Deals Pipeline Kanban](docs/images/deals_pipeline.png)

### 4. Multi-Entity Global Omnisearch (`Cmd/Ctrl + K`)
> Instant token-ranked fuzzy search across contacts, deals, activities, and support tickets with keyboard navigation.

![Global Omnisearch](docs/images/global_search.png)

### 5. Contact Intelligence & AI Lead Scoring
> Complete customer lifecycle tracking with AI-powered engagement scoring (0–100), full interaction timelines, and contact guards.

![Contact Intelligence & AI Lead Scoring](docs/images/contacts_intelligence.png)

### 6. Dual-Track Authentication & Enterprise Persona Simulator
> Production Google OAuth 2.0 PKCE flow paired with a 1-click zero-friction demo persona simulator for instant testing.

![Dual-Track Authentication Guard](docs/images/auth_guard.png)

---

## ✨ Core Platform Modules

- **AI Assistant Studio (`/ai-agents`)**: Natural-language CRM copilot with saved conversations, token streaming, a live execution timeline, choice cards for missing details, and approval cards (with editable fields and email preview) before any change is made.
- **Global Omnisearch (`Cmd/Ctrl + K`)**: Token-ranked fuzzy multi-entity search across contacts, deals, timeline activities, and support tickets with keyboard navigation.
- **Deals & Pipeline Management (`/deals`)**: Interactive multi-stage kanban funnel (Prospecting → Qualification → Proposal → Negotiation → Closed Won/Lost) with AI win-probability calibration and deal-risk analysis.
- **Lead & Contact Intelligence (`/contacts`)**: Complete lifecycle tracking, AI-powered engagement scoring, contact deletion guards, and timeline history.
- **Multi-Channel Campaigns (`/campaigns`)**: AI-assisted campaign creation, audience segmentation, email/SMS template generation, and dispatch statistics.
- **Support Tickets (`/tickets`)**: Incident tracking, SLA priority levels, status workflows, and customer history association.
- **Google Calendar Grid (`/calendar`)**: Native time-grid schedule coordination tied directly to CRM contacts and scheduled meetings.
- **Dual-Track Authentication (`/login`)**: Production-grade Google OAuth 2.0 with dynamic origin preservation, alongside an instant 1-click Demo Persona Simulator.
- **Outbound Email Engine**: Dual-tier delivery through Resend API with automatic SMTP fallback and CRM interaction logging.

---

## 🚀 Quick Start Guide

### Option 1: 1-Click Live Public Demo (Recommended)

Launch both backend, frontend, and a public Cloudflare HTTPS tunnel with a single script:

```bash
./start_tunnel.sh
```

### Option 2: Local Development Setup

#### 1. Backend (FastAPI)

```bash
cd backend

# Activate virtual environment
source ../.venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Run FastAPI backend with auto-reload (seeds SQLite DB automatically on startup)
python -m uvicorn app.main:app --host 0.0.0.0 --port 8000 --reload
```

- **Swagger API Docs**: `http://localhost:8000/docs`
- **Health Check**: `http://localhost:8000/api/health`

#### 2. Frontend (Next.js)

```bash
cd frontend

# Install dependencies
npm install

# Run frontend development server
npm run dev
```

- **Web Application UI**: `http://localhost:3000`

---

## 🧪 Testing & Benchmark Evaluations

### Backend Unit & Integration Tests (63 Tests)

Run the isolated test suite using in-memory SQLite fixtures and mocked external APIs:

```bash
cd backend
pytest -v tests
```

### Agent Evaluation Suite (29 scenarios)

Scenarios cover filtered queries, follow-ups with pronouns, writes that must stop at approval, missing-value questions, ambiguous names, email (including rejected sends), analysis tools and error recovery. Each runs on a throwaway seeded copy of the database with email mocked.

```bash
python -m agents.evals.runner              # scripted model: deterministic, free (also runs in pytest)
python -m agents.evals.runner --live       # real model via OpenRouter: tool-choice accuracy, latency, cost
pytest backend/tests                       # includes the scripted evals
```

---

## ⚙️ Environment Configuration

Create a `.env` file in the project root or `backend/` directory:

```env
# AI Gateway (OpenRouter)
OPENROUTER_API_KEY=your_openrouter_api_key
OPENROUTER_MODEL=google/gemini-2.5-flash-lite

# Dual-Tier Outbound Email
GMAIL_USER=you@gmail.com                    # Primary: Gmail SMTP, emails any recipient
GMAIL_APP_PASSWORD=xxxx xxxx xxxx xxxx      # https://myaccount.google.com/apppasswords
RESEND_API_KEY=                             # Fallback only (own-email-only until a domain is verified)
SMTP_HOST=                                  # Optional: other SMTP providers (default smtp.gmail.com)
SMTP_PORT=587
SMTP_USER=
SMTP_PASSWORD=

# Dual-Track Auth / Google SSO (Optional)
GOOGLE_CLIENT_ID=your_google_client_id
GOOGLE_CLIENT_SECRET=your_google_client_secret
JWT_SECRET_KEY=your_jwt_secret_key

# URLs & Database
FRONTEND_URL=http://localhost:3000
BACKEND_URL=http://localhost:8000
DATABASE_URL=sqlite:///./neuronforce.db      # Or postgresql://user:pass@host:5432/neuronforce
```

---

## 📖 System Architecture & High-Level Design (HLD)

For architectural diagrams, data flows, and technical decisions, refer to:

- 🤖 **[Agentic System High-Level Design (HLD)](docs/HLD_AGENTIC_SYSTEM.md)**: Cyclic LangGraph StateGraph, multi-turn session memory, pronoun resolution, subagents, and evaluation harness.
- ⚡ **[Backend System High-Level Design (HLD)](docs/HLD_BACKEND_SYSTEM.md)**: Modular Monolith ASGI architecture, request lifecycle, relational ER diagram, dual-track auth, and outbound email engine.
- ⚖️ **[System Design Decisions & Trade-Offs (30 Decisions)](docs/SYSTEM_DESIGN_DECISIONS.md)**: Detailed trade-off matrix, CAP theorem analysis, and interview pitch scripts.
