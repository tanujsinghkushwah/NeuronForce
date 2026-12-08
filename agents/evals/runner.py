"""
Eval runner for the tool-calling agent.

    python -m agents.evals.runner              # CI mode: scripted model, deterministic, free
    python -m agents.evals.runner --live       # real model via OpenRouter: measures tool-choice accuracy + cost
    python -m agents.evals.runner --filter write_ --live

Each scenario gets its own copy of a freshly seeded SQLite DB (the dev DB is never touched) and email is
always mocked, in live mode too. Writes ``eval_report.json`` next to this file.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import shutil
import sys
import tempfile
import time
import uuid
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Dict, List, Optional
from unittest.mock import patch

REPO_ROOT = Path(__file__).resolve().parent.parent.parent
for p in (REPO_ROOT, REPO_ROOT / "backend"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker

from agents.evals.dataset import SCENARIOS, Scenario
from agents.orchestrator import runtime
from agents.orchestrator.llm import reset_model_cache, set_model_factory
from agents.orchestrator.stream import stream_turn
from agents.orchestrator.testing import ScriptedChatModel
from agents.tools.registry import ToolContext

REPORT_PATH = Path(__file__).parent / "eval_report.json"


@dataclass
class ScenarioResult:
    id: str
    category: str
    passed: bool
    failures: List[str] = field(default_factory=list)
    tools: List[str] = field(default_factory=list)
    asked: int = 0
    approvals: int = 0
    emails: int = 0
    reply: str = ""
    latency_ms: int = 0
    cost_usd: float = 0.0
    llm_calls: int = 0


# --- deterministic stand-in for the analysis tools' LLM (fake mode only) ---------------------------


def _fake_llm_json(system: str, user: str, *a: Any, **k: Any) -> Dict[str, Any]:
    low = system.lower()
    if "lead-scoring" in low:
        data = {
            "lead_name": "X",
            "score": 91,
            "tier": "hot",
            "factors": ["engaged"],
            "recommendation": "call",
        }
    elif "revenue-intelligence" in low:
        data = {
            "deal_title": "X",
            "win_probability": 0.6,
            "risk_tier": "medium",
            "key_risk_factors": ["stalled"],
        }
    elif "customer-success" in low:
        data = {
            "overall_churn_risk": "elevated",
            "total_arr_at_risk": 100000.0,
            "at_risk_accounts": [],
        }
    elif "copywriter" in low:
        data = {
            "recipient": "X",
            "subject": "Following up",
            "body": "Hi,\n\nFollowing up.\n\nBest",
            "tone": "friendly",
        }
    elif "chief-of-staff" in low:
        data = {
            "meeting_title": "Sync",
            "executive_summary": "Pilot in Q1",
            "key_decisions": ["pilot"],
            "action_items": [],
        }
    else:
        data = {"name": "Campaign", "subject": "Hello", "body_text": "Body"}
    return {"data": data, "model": "fake", "latency_ms": 1, "usage": {}}


# --- driver ------------------------------------------------------------------------------------------


def _auto_answers(request: Dict[str, Any]) -> Dict[str, Any]:
    out: Dict[str, Any] = {}
    for f in request["fields"]:
        if f.get("suggested") not in (None, ""):
            out[f["key"]] = f["suggested"]
        elif f.get("options"):
            out[f["key"]] = f["options"][0]["value"]
    return out


async def _drive(sc: Scenario, ctx: ToolContext, model_name: str) -> Dict[str, Any]:
    graph = await runtime.get_graph()
    thread_id = f"eval-{uuid.uuid4().hex[:8]}"
    answers_iter = iter(sc.answers if isinstance(sc.answers, list) else [])
    approvals_iter = iter(sc.approvals)
    auto = sc.answers == "auto"

    events: List[Dict[str, Any]] = []
    started = time.perf_counter()
    for turn, message in enumerate([sc.prompt] + sc.followups, start=1):
        segment = [
            e
            async for e in stream_turn(
                graph,
                thread_id=thread_id,
                ctx=ctx,
                model_name=model_name,
                user_message=message,
                turn=turn,
            )
        ]
        events += segment
        for _ in range(
            8
        ):  # resume until the agent is done (or we run out of scripted replies)
            last = next(
                (
                    e
                    for e in reversed(segment)
                    if e["event"]
                    in ("input_required", "approval_required", "message_done", "error")
                ),
                None,
            )
            if not last or last["event"] in ("message_done", "error"):
                break
            if last["event"] == "input_required":
                req = last["data"]["request"]
                nxt = _auto_answers(req) if auto else next(answers_iter, None)
                if nxt is None:
                    break
                resume: Any = nxt
            else:
                decision = next(approvals_iter, None)
                if decision is None:
                    break
                resume = {
                    "decisions": [
                        {
                            "id": a["id"],
                            "approve": decision is not False,
                            "args": decision if isinstance(decision, dict) else None,
                        }
                        for a in last["data"]["actions"]
                    ]
                }
            segment = [
                e
                async for e in stream_turn(
                    graph,
                    thread_id=thread_id,
                    ctx=ctx,
                    model_name=model_name,
                    resume=resume,
                )
            ]
            events += segment
    return {"events": events, "wall_ms": int((time.perf_counter() - started) * 1000)}


def _check(
    sc: Scenario, res: ScenarioResult, db: Any, last_system: Optional[str], live: bool
) -> None:
    f = res.failures
    if any(e == "error" for e in res.tools):
        f.append("an error event was emitted")
    for t in sc.expect_tools:
        if t not in res.tools:
            f.append(
                f"expected tool '{t}' was not used successfully (used: {res.tools})"
            )
    for t in sc.forbid_tools:
        if t in res.tools:
            f.append(f"forbidden tool '{t}' ran")
    if sc.expect_asked is True and res.asked == 0:
        f.append("expected a question with choices, none was asked")
    if sc.expect_asked is False and res.asked > 0:
        f.append("asked the user for details that were already known")
    if sc.expect_approval is True and res.approvals == 0:
        f.append("expected an approval card")
    if sc.expect_approval is False and res.approvals > 0:
        f.append("asked for approval on a read-only request")
    for s in sc.reply_contains:
        if not any(
            alt.strip().lower() in res.reply.lower() for alt in s.split("|")
        ):  # "a|b" = either wording
            f.append(f"reply missing '{s}'")
    if sc.expect_emails is not None and res.emails != sc.expect_emails:
        f.append(f"expected {sc.expect_emails} email(s) sent, got {res.emails}")
    if not live:  # scripted prompts make this check meaningful only in fake mode
        for s in sc.system_contains:
            if not last_system or s not in last_system:
                f.append(f"system prompt missing '{s}'")
    if sc.check_db is not None and not sc.check_db(db):
        f.append("database post-condition failed")
    if not res.reply.strip():
        f.append("no final reply")


async def _run(
    sc: Scenario, template_db: Path, live: bool, tmp: Path
) -> ScenarioResult:
    db_file = tmp / f"{sc.id}.db"
    shutil.copy(template_db, db_file)
    engine = create_engine(
        f"sqlite:///{db_file}", connect_args={"check_same_thread": False}
    )
    db = sessionmaker(bind=engine)()
    try:
        if sc.seed:
            sc.seed(db)
        emails: List[Dict[str, Any]] = []

        def fake_send(**kw: Any) -> Dict[str, Any]:
            emails.append(kw)
            return {
                "success": True,
                "sent_live": False,
                "delivery_status": "mocked (eval)",
                "activity_id": None,
            }

        model = None
        if not live:
            model = ScriptedChatModel(script=list(sc.script))
            set_model_factory(lambda role: model)
        else:
            set_model_factory(None)

        patches = [patch("agents.tools.email_tools.send_email_message", fake_send)]
        if not live:
            patches.append(patch("agents.tools.analysis.call_llm_json", _fake_llm_json))
        for p in patches:
            p.start()
        try:
            out = await _drive(
                sc, ToolContext(db=db), "scripted" if not live else "live"
            )
        finally:
            for p in patches:
                p.stop()

        ev = out["events"]
        tools = [
            e["data"]["name"]
            for e in ev
            if e["event"] == "step"
            and e["data"].get("kind") == "tool"
            and e["data"].get("status") == "done"
        ]
        tele = [e["data"] for e in ev if e["event"] == "telemetry"]
        done = [e["data"] for e in ev if e["event"] == "message_done"]
        res = ScenarioResult(
            id=sc.id,
            category=sc.category,
            passed=False,
            tools=tools,
            asked=sum(1 for e in ev if e["event"] == "input_required"),
            approvals=sum(1 for e in ev if e["event"] == "approval_required"),
            emails=len(emails),
            reply=done[-1]["text"] if done else "",
            latency_ms=out["wall_ms"],
            cost_usd=sum(t["cost_usd"] for t in tele[-1:]) if tele else 0.0,
            llm_calls=tele[-1]["llm_calls"] if tele else 0,
        )
        for e in ev:
            if e["event"] == "error":
                res.failures.append(f"error event: {e['data'].get('message')}")
        last_system = model.seen[-1][0].content if model and model.seen else None
        _check(sc, res, db, last_system, live)
        res.passed = not res.failures
        return res
    finally:
        db.close()
        engine.dispose()


def _build_template(tmp: Path) -> Path:
    from app.database import Base
    from scripts.seed_data import seed_database

    template = tmp / "template.db"
    engine = create_engine(
        f"sqlite:///{template}", connect_args={"check_same_thread": False}
    )
    Base.metadata.create_all(bind=engine)
    s = sessionmaker(bind=engine)()
    try:
        seed_database(s)
    finally:
        s.close()
        engine.dispose()
    return template


def run_scenario(
    sc: Scenario, template_db: Path, tmp: Path, live: bool = False
) -> ScenarioResult:
    runtime.use_memory_checkpointer(True)
    try:
        return asyncio.run(_run(sc, template_db, live, tmp))
    finally:
        set_model_factory(None)
        reset_model_cache()


def run_all(live: bool = False, only: Optional[str] = None) -> Dict[str, Any]:
    scenarios = [s for s in SCENARIOS if not only or only in s.id or only == s.category]
    with tempfile.TemporaryDirectory() as d:
        tmp = Path(d)
        template = _build_template(tmp)
        results = [run_scenario(s, template, tmp, live) for s in scenarios]

    lat = sorted(r.latency_ms for r in results)
    by_cat: Dict[str, List[bool]] = {}
    for r in results:
        by_cat.setdefault(r.category, []).append(r.passed)
    report = {
        "mode": "live" if live else "scripted",
        "total": len(results),
        "passed": sum(r.passed for r in results),
        "accuracy": round(sum(r.passed for r in results) / max(1, len(results)), 3),
        "by_category": {k: f"{sum(v)}/{len(v)}" for k, v in by_cat.items()},
        "latency_ms": {
            "avg": int(sum(lat) / max(1, len(lat))),
            "p50": lat[len(lat) // 2] if lat else 0,
            "p95": lat[min(len(lat) - 1, int(len(lat) * 0.95))] if lat else 0,
        },
        "total_cost_usd": round(sum(r.cost_usd for r in results), 5),
        "scenarios": [r.__dict__ for r in results],
    }
    return report


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument(
        "--live",
        action="store_true",
        help="use the real model via OpenRouter (costs tokens)",
    )
    ap.add_argument("--filter", default=None, help="scenario id substring or category")
    args = ap.parse_args()
    report = run_all(live=args.live, only=args.filter)
    REPORT_PATH.write_text(json.dumps(report, indent=2, default=str))
    print(
        f"\nMode: {report['mode']}   {report['passed']}/{report['total']} passed ({report['accuracy']:.0%})"
    )
    print("By category:", report["by_category"])
    print("Latency ms:", report["latency_ms"], "  cost: $", report["total_cost_usd"])
    for r in report["scenarios"]:
        if not r["passed"]:
            print(f"  ✗ {r['id']}: " + "; ".join(r["failures"]))
    return 0 if report["passed"] == report["total"] else 1


if __name__ == "__main__":
    sys.exit(main())
