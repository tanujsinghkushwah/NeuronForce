"""
Analysis / generation tools (the former "subagents"), now registry tools.

Each tool fetches its own *focused* context by id (no table dumps) and asks the LLM for strict JSON.
There is NO simulated fallback: if the model is unreachable the tool fails loudly, so users never see
canned output that looks like real analysis. They never write to the CRM; ``draft_email`` only drafts
(sending is the separate, approval-gated ``send_email`` tool).
"""

from __future__ import annotations

import json
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field
from sqlalchemy import func

from app.models.activity import Activity
from app.models.calendar import CalendarEvent
from app.models.contact import Contact
from app.models.deal import Deal
from app.models.enums import DealStage
from app.models.ticket import Ticket, TicketStatus

from agents.subagents.llm_client import call_llm_json
from agents.tools.common import (
    activity_row,
    contact_entity,
    contact_row,
    deal_entity,
    deal_row,
    event_row,
    full_name,
    iso,
    ticket_row,
)
from agents.tools.registry import ToolContext, ToolResult, agent_tool

LLM_DOWN = (
    "The AI model is unavailable right now (no API key configured or the provider did not respond), "
    "so this analysis could not be produced."
)


def _ask_llm(system: str, payload: Dict[str, Any]) -> Optional[Dict[str, Any]]:
    res = call_llm_json(system, json.dumps(payload, default=str)[:12000])
    if res and isinstance(res.get("data"), dict):
        data = dict(res["data"])
        data["_meta"] = {
            "model": res.get("model"),
            "latency_ms": res.get("latency_ms"),
            "usage": res.get("usage"),
        }
        return data
    return None


def _recent_activities(
    ctx: ToolContext,
    *,
    contact_id: Optional[int] = None,
    deal_id: Optional[int] = None,
    n: int = 8,
):
    q = ctx.db.query(Activity)
    if contact_id:
        q = q.filter(Activity.contact_id == contact_id)
    if deal_id:
        q = q.filter(Activity.deal_id == deal_id)
    return q.order_by(Activity.created_at.desc()).limit(n).all()


# =================================================================================================
# score_lead
# =================================================================================================


class ScoreLeadArgs(BaseModel):
    contact_id: int


@agent_tool(
    name="score_lead",
    domain="analysis",
    risk="read",
    args=ScoreLeadArgs,
    description="AI lead score (0-100), tier, ICP fit, signals and next step for ONE contact, from real CRM data.",
    summary="Score a lead",
)
def score_lead(ctx: ToolContext, args: ScoreLeadArgs) -> ToolResult:
    c = ctx.db.query(Contact).filter(Contact.id == args.contact_id).first()
    if not c:
        return ToolResult.fail(f"Contact #{args.contact_id} not found.")
    acts = _recent_activities(ctx, contact_id=c.id)
    payload = {
        "contact": {
            **contact_row(c),
            "industry": c.industry,
            "source": c.source,
            "notes": (c.notes or "")[:400],
        },
        "deals": [deal_row(d) for d in c.deals[:5]],
        "recent_activities": [activity_row(a) for a in acts],
        "open_tickets": ctx.db.query(Ticket)
        .filter(
            Ticket.contact_id == c.id,
            Ticket.status.in_([TicketStatus.OPEN, TicketStatus.IN_PROGRESS]),
        )
        .count(),
    }
    system = (
        "You are an enterprise lead-scoring analyst. Use ONLY the provided CRM data. Return JSON: "
        '{"lead_name": str, "company": str, "score": int 0-100, "tier": "hot|warm|cold", '
        '"icp_match_score": float 0-1, "factors": [str], "recommendation": str, "suggested_next_step": str}'
    )
    out = _ask_llm(system, payload)
    if not out:
        return ToolResult.fail(LLM_DOWN)
    return ToolResult(
        data=out,
        summary=f"{full_name(c)}: score {out.get('score')} ({out.get('tier')})",
        entities=[contact_entity(c)],
    )


# =================================================================================================
# assess_deal_risk
# =================================================================================================


class AssessDealRiskArgs(BaseModel):
    deal_id: int


@agent_tool(
    name="assess_deal_risk",
    domain="analysis",
    risk="read",
    args=AssessDealRiskArgs,
    description="Win probability, risk tier, risk factors and mitigations for ONE deal, from its real history.",
    summary="Assess a deal's win probability and risks",
)
def assess_deal_risk(ctx: ToolContext, args: AssessDealRiskArgs) -> ToolResult:
    d = ctx.db.query(Deal).filter(Deal.id == args.deal_id).first()
    if not d:
        return ToolResult.fail(f"Deal #{args.deal_id} not found.")
    now = datetime.now()
    upcoming = (
        ctx.db.query(CalendarEvent)
        .filter(CalendarEvent.deal_id == d.id, CalendarEvent.start_time >= now)
        .order_by(CalendarEvent.start_time)
        .limit(3)
        .all()
    )
    acts = _recent_activities(ctx, deal_id=d.id)
    payload = {
        "today": now.date().isoformat(),
        "deal": {
            **deal_row(d),
            "description": (d.description or "")[:400],
            "last_updated": iso(d.updated_at),
        },
        "contacts": [contact_row(c) for c in d.contacts[:5]],
        "recent_activities": [activity_row(a) for a in acts],
        "upcoming_meetings": [event_row(e) for e in upcoming],
        "open_tickets_for_account": ctx.db.query(Ticket)
        .filter(
            Ticket.deal_id == d.id,
            Ticket.status.in_([TicketStatus.OPEN, TicketStatus.IN_PROGRESS]),
        )
        .count(),
    }
    system = (
        "You are a revenue-intelligence analyst. Use ONLY the provided data; say so when evidence is thin. "
        'Return JSON: {"deal_title": str, "company": str, "win_probability": float 0-1, '
        '"risk_tier": "low|medium|high|critical", "key_risk_factors": [str], "buying_signals": [str], '
        '"mitigation_actions": [str], "decision_timeline": str}'
    )
    out = _ask_llm(system, payload)
    if not out:
        return ToolResult.fail(LLM_DOWN)
    out["deal_title"] = out.get("deal_title") or d.title
    return ToolResult(
        data=out,
        summary=f"{d.title}: win probability {out.get('win_probability')}, risk {out.get('risk_tier')}",
        entities=[deal_entity(d)],
    )


# =================================================================================================
# detect_churn_risk
# =================================================================================================


class DetectChurnArgs(BaseModel):
    company: Optional[str] = Field(
        default=None,
        description="One account to check. Omit to scan top customer accounts.",
    )


@agent_tool(
    name="detect_churn_risk",
    domain="analysis",
    risk="read",
    args=DetectChurnArgs,
    description=(
        "Churn-risk assessment from real signals: open/overdue tickets, days since last contact, won ARR. "
        "For one company or across the top customer accounts."
    ),
    summary="Detect accounts at risk of churn",
)
def detect_churn_risk(ctx: ToolContext, args: DetectChurnArgs) -> ToolResult:
    now = datetime.now()
    q = ctx.db.query(Deal.company, func.sum(Deal.value), func.count(Deal.id)).filter(
        Deal.stage == DealStage.CLOSED_WON, Deal.company.isnot(None)
    )
    if args.company:
        q = q.filter(Deal.company.ilike(f"%{args.company}%"))
    accounts = (
        q.group_by(Deal.company).order_by(func.sum(Deal.value).desc()).limit(10).all()
    )
    if not accounts:
        return ToolResult.fail(
            f"No customer accounts (closed-won deals) found{' for ' + args.company if args.company else ''}."
        )
    signals: List[Dict[str, Any]] = []
    for company, arr, n_deals in accounts:
        contacts = ctx.db.query(Contact).filter(Contact.company == company).all()
        ids = [c.id for c in contacts]
        last = max(
            (c.last_contacted for c in contacts if c.last_contacted), default=None
        )
        tickets = (
            ctx.db.query(Ticket).filter(Ticket.contact_id.in_(ids)).all() if ids else []
        )
        open_t = [
            t
            for t in tickets
            if t.status in (TicketStatus.OPEN, TicketStatus.IN_PROGRESS)
        ]
        signals.append(
            {
                "account": company,
                "arr": arr,
                "won_deals": n_deals,
                "contacts": len(contacts),
                "days_since_last_contact": (now - last).days if last else None,
                "open_tickets": len(open_t),
                "sla_breached_tickets": sum(
                    1 for t in open_t if t.sla_due_at and t.sla_due_at < now
                ),
                "critical_or_high_tickets": sum(
                    1
                    for t in open_t
                    if t.priority and t.priority.value in ("high", "critical")
                ),
                "tickets": [ticket_row(t) for t in open_t[:3]],
            }
        )
    system = (
        "You are a customer-success analyst. Use ONLY these measured signals; do not invent usage data. "
        'Return JSON: {"overall_churn_risk": "low|moderate|elevated|critical", "total_arr_at_risk": float, '
        '"at_risk_accounts": [{"account_name": str, "churn_probability": float 0-1, "risk_tier": "critical|high|medium", '
        '"primary_signals": [str], "arr": float}], "recommended_retention_playbook": [str], '
        '"preventable_percentage": float 0-1}'
    )
    out = _ask_llm(system, {"today": now.date().isoformat(), "accounts": signals})
    if not out:
        return ToolResult.fail(LLM_DOWN)
    return ToolResult(
        data=out,
        summary=f"Churn risk: {out.get('overall_churn_risk')}, ARR at risk ${float(out.get('total_arr_at_risk') or 0):,.0f}",
    )


# =================================================================================================
# draft_email
# =================================================================================================


class DraftEmailArgs(BaseModel):
    contact_id: int
    goal: str = Field(
        description="What the email should achieve, e.g. 'follow up on the renewal proposal'."
    )
    tone: Optional[str] = Field(
        default=None, description="executive | collaborative | urgent | friendly"
    )
    deal_id: Optional[int] = None
    key_points: Optional[str] = Field(
        default=None, description="Facts the user wants included."
    )


@agent_tool(
    name="draft_email",
    domain="email",
    risk="read",
    args=DraftEmailArgs,
    description=(
        "Draft a personalised email to ONE contact. Only drafts: it does NOT send. To send, call send_email "
        "with the subject and body returned here."
    ),
    summary="Draft a personalised email",
)
def draft_email(ctx: ToolContext, args: DraftEmailArgs) -> ToolResult:
    c = ctx.db.query(Contact).filter(Contact.id == args.contact_id).first()
    if not c:
        return ToolResult.fail(f"Contact #{args.contact_id} not found.")
    deal = (
        ctx.db.query(Deal).filter(Deal.id == args.deal_id).first()
        if args.deal_id
        else (c.deals[0] if c.deals else None)
    )
    payload = {
        "sender": {
            "name": ctx.user_label,
            "role": getattr(ctx.user, "role", "sales_rep"),
        },
        "recipient": contact_row(c),
        "deal": deal_row(deal) if deal else None,
        "recent_activities": [
            activity_row(a) for a in _recent_activities(ctx, contact_id=c.id, n=5)
        ],
        "goal": args.goal,
        "tone": args.tone or "collaborative",
        "key_points": args.key_points,
    }
    system = (
        "You are an executive B2B sales copywriter. Write a concise, personalised email using ONLY the provided "
        "facts; never invent numbers, dates or commitments. Sign off with the sender's name. Return JSON: "
        '{"recipient": str, "subject": str, "body": str, "key_value_prop": str, "call_to_action": str, '
        '"tone": str, "alternative_subjects": [str]}'
    )
    out = _ask_llm(system, payload)
    if not out:
        return ToolResult.fail(LLM_DOWN)
    out["to_email"] = c.email
    out["contact_id"] = c.id
    return ToolResult(
        data=out,
        summary=f"Drafted email to {full_name(c)}: '{out.get('subject')}'",
        entities=[contact_entity(c)],
    )


# =================================================================================================
# summarize_meeting
# =================================================================================================


class SummarizeMeetingArgs(BaseModel):
    notes: str = Field(description="Raw meeting notes or transcript to summarise.")
    title: Optional[str] = None


@agent_tool(
    name="summarize_meeting",
    domain="analysis",
    risk="read",
    args=SummarizeMeetingArgs,
    description="Summarise meeting notes or a call transcript the user pasted: decisions, action items with owners, sentiment and CRM impact. Always use this when the user supplies notes to summarise.",
    summary="Summarise meeting notes into actions",
)
def summarize_meeting(ctx: ToolContext, args: SummarizeMeetingArgs) -> ToolResult:
    system = (
        "You are an executive chief-of-staff. Extract only what the notes state. Return JSON: "
        '{"meeting_title": str, "executive_summary": str, "key_decisions": [str], '
        '"action_items": [{"task": str, "owner": str, "due_date": str}], '
        '"sentiment": "very_positive|positive|neutral|cautious", "crm_impact": str}'
    )
    out = _ask_llm(system, {"title": args.title, "notes": args.notes[:8000]})
    if not out:
        return ToolResult.fail(LLM_DOWN)
    return ToolResult(
        data=out, summary=f"Summarised: {out.get('meeting_title') or 'meeting'}"
    )


# =================================================================================================
# draft_campaign
# =================================================================================================


class DraftCampaignArgs(BaseModel):
    brief: str = Field(description="What the campaign is about / its goal.")
    channels: Optional[List[str]] = Field(
        default=None, description="Email, X, Instagram, LinkedIn"
    )
    deal_id: Optional[int] = None


@agent_tool(
    name="draft_campaign",
    domain="campaigns",
    risk="read",
    args=DraftCampaignArgs,
    description="Generate campaign copy (name, subject, body, social posts). Draft only; use create_campaign to save it.",
    summary="Generate campaign copy",
)
def draft_campaign(ctx: ToolContext, args: DraftCampaignArgs) -> ToolResult:
    deal = (
        ctx.db.query(Deal).filter(Deal.id == args.deal_id).first()
        if args.deal_id
        else None
    )
    channels = args.channels or ["Email"]
    system = (
        "You are a B2B growth-marketing director. Use only provided facts. Return JSON: "
        '{"name": str, "subject": str, "preview_text": str, "target_segment": str, "x_post": str, '
        '"instagram_caption": str, "body_text": str}'
    )
    out = _ask_llm(
        system,
        {
            "brief": args.brief,
            "channels": channels,
            "deal": deal_row(deal) if deal else None,
        },
    )
    if not out:
        return ToolResult.fail(LLM_DOWN)
    out["channels"] = channels
    return ToolResult(
        data=out,
        summary=f"Drafted campaign copy '{out.get('name')}'",
        entities=[deal_entity(deal)] if deal else [],
    )
