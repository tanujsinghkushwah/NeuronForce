"use client";

import React from "react";
import Link from "next/link";
import {
  AlertTriangle,
  Award,
  CheckCircle2,
  ExternalLink,
  FileText,
  Mail,
  Megaphone,
  Send,
  ShieldAlert,
} from "lucide-react";
import { AgentEntity, AgentStep } from "../../types/agent";

const TYPE_STYLE: Record<string, string> = {
  contact: "text-cyan-300 border-cyan-500/30 bg-cyan-500/10",
  deal: "text-emerald-300 border-emerald-500/30 bg-emerald-500/10",
  ticket: "text-amber-300 border-amber-500/30 bg-amber-500/10",
  event: "text-indigo-300 border-indigo-500/30 bg-indigo-500/10",
  campaign: "text-fuchsia-300 border-fuchsia-500/30 bg-fuchsia-500/10",
};

export function EntityChips({ entities, max = 6 }: { entities: AgentEntity[]; max?: number }) {
  const seen = new Set<string>();
  const unique = entities.filter((e) => {
    const k = `${e.type}:${e.id}`;
    if (seen.has(k)) return false;
    seen.add(k);
    return true;
  });
  if (!unique.length) return null;
  return (
    <div className="flex flex-wrap gap-1.5">
      {unique.slice(0, max).map((e) => (
        <Link
          key={`${e.type}:${e.id}`}
          href={e.href || "#"}
          className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full border text-[10px] font-semibold hover:brightness-125 transition ${
            TYPE_STYLE[e.type] || "text-slate-300 border-white/10 bg-white/5"
          }`}
        >
          <span className="uppercase opacity-70">{e.type}</span>
          {e.label}
          <ExternalLink className="w-2.5 h-2.5 opacity-60" />
        </Link>
      ))}
      {unique.length > max && <span className="text-[10px] text-slate-500 self-center">+{unique.length - max} more</span>}
    </div>
  );
}

const List = ({ items, tone = "text-slate-300" }: { items?: string[]; tone?: string }) =>
  items && items.length ? (
    <ul className="space-y-1">
      {items.map((x, i) => (
        <li key={i} className={`text-[11px] leading-relaxed flex gap-1.5 ${tone}`}>
          <span className="opacity-50">•</span>
          {x}
        </li>
      ))}
    </ul>
  ) : null;

const Shell = ({
  icon: Icon,
  title,
  badge,
  children,
}: {
  icon: React.ComponentType<{ className?: string }>;
  title: string;
  badge?: React.ReactNode;
  children: React.ReactNode;
}) => (
  <div className="rounded-xl border border-white/10 bg-slate-950/60 overflow-hidden">
    <div className="px-3 py-2 border-b border-white/5 flex items-center gap-2 text-[11px] font-bold text-slate-200">
      <Icon className="w-3.5 h-3.5 text-cyan-400" />
      {title}
      <span className="ml-auto">{badge}</span>
    </div>
    <div className="p-3 space-y-2.5">{children}</div>
  </div>
);

const tierTone = (t?: string) =>
  ({ hot: "text-emerald-300", warm: "text-amber-300", cold: "text-sky-300", low: "text-emerald-300", medium: "text-amber-300", high: "text-orange-300", critical: "text-rose-300", moderate: "text-amber-300", elevated: "text-orange-300" })[
    (t || "").toLowerCase()
  ] || "text-slate-300";

const Label = ({ children }: { children: React.ReactNode }) => (
  <div className="text-[10px] uppercase tracking-wider font-bold text-slate-500 mb-1">{children}</div>
);

function Analysis({ step, onFollowUp }: { step: AgentStep; onFollowUp?: (t: string) => void }) {
  const d = step.result || {};
  switch (step.name) {
    case "score_lead":
      return (
        <Shell icon={Award} title={`Lead score · ${d.lead_name || ""}`} badge={<span className={`font-mono ${tierTone(d.tier)}`}>{String(d.tier || "").toUpperCase()}</span>}>
          <div className="flex items-center gap-4">
            <div className="text-3xl font-black text-white tabular-nums">{d.score}<span className="text-sm text-slate-500">/100</span></div>
            <div className="text-[11px] text-slate-400">ICP match {Math.round((d.icp_match_score || 0) * 100)}%</div>
          </div>
          <div><Label>Signals</Label><List items={d.factors} /></div>
          {d.recommendation && <div className="text-[11px] text-cyan-200">{d.recommendation}</div>}
          {d.suggested_next_step && <div className="text-[11px] text-emerald-300">Next: {d.suggested_next_step}</div>}
        </Shell>
      );
    case "assess_deal_risk":
      return (
        <Shell icon={ShieldAlert} title={`Deal risk · ${d.deal_title || ""}`} badge={<span className={`font-mono ${tierTone(d.risk_tier)}`}>{String(d.risk_tier || "").toUpperCase()}</span>}>
          <div className="flex items-baseline gap-2">
            <div className="text-3xl font-black text-white tabular-nums">{Math.round((d.win_probability || 0) * 100)}%</div>
            <div className="text-[11px] text-slate-400">win probability{d.decision_timeline ? ` · ${d.decision_timeline}` : ""}</div>
          </div>
          <div><Label>Risks</Label><List items={d.key_risk_factors} tone="text-rose-200" /></div>
          <div><Label>Buying signals</Label><List items={d.buying_signals} tone="text-emerald-200" /></div>
          <div><Label>Mitigations</Label><List items={d.mitigation_actions} /></div>
        </Shell>
      );
    case "detect_churn_risk":
      return (
        <Shell icon={AlertTriangle} title="Churn risk" badge={<span className={`font-mono ${tierTone(d.overall_churn_risk)}`}>{String(d.overall_churn_risk || "").toUpperCase()}</span>}>
          <div className="text-[11px] text-slate-400">ARR at risk <span className="text-white font-bold">${Number(d.total_arr_at_risk || 0).toLocaleString()}</span></div>
          <div className="space-y-1.5">
            {(d.at_risk_accounts || []).map((a: any, i: number) => (
              <div key={i} className="rounded-lg bg-white/[0.03] border border-white/5 p-2">
                <div className="flex items-center gap-2 text-[11px]">
                  <span className="font-semibold text-white">{a.account_name}</span>
                  <span className={`font-mono ${tierTone(a.risk_tier)}`}>{Math.round((a.churn_probability || 0) * 100)}%</span>
                  <span className="ml-auto text-slate-400">${Number(a.arr || 0).toLocaleString()}</span>
                </div>
                <List items={a.primary_signals} />
              </div>
            ))}
          </div>
          <div><Label>Playbook</Label><List items={d.recommended_retention_playbook} /></div>
        </Shell>
      );
    case "draft_email":
      return (
        <Shell icon={Mail} title={`Email draft · ${d.recipient || ""}`} badge={d.to_email && <span className="font-mono text-slate-400">{d.to_email}</span>}>
          <div className="text-xs font-semibold text-white">{d.subject}</div>
          <div className="text-[11px] text-slate-300 whitespace-pre-wrap leading-relaxed">{d.body}</div>
          {onFollowUp && (
            <button onClick={() => onFollowUp("Send that email")} className="px-3 py-1.5 rounded-lg bg-cyan-600/20 hover:bg-cyan-600/30 border border-cyan-500/30 text-cyan-200 text-[11px] font-semibold flex items-center gap-1.5 cursor-pointer">
              <Send className="w-3 h-3" /> Send this email
            </button>
          )}
        </Shell>
      );
    case "summarize_meeting":
      return (
        <Shell icon={FileText} title={d.meeting_title || "Meeting summary"} badge={<span className="text-slate-400">{d.sentiment}</span>}>
          <div className="text-[11px] text-slate-300 leading-relaxed">{d.executive_summary}</div>
          <div><Label>Decisions</Label><List items={d.key_decisions} /></div>
          <div>
            <Label>Action items</Label>
            <List items={(d.action_items || []).map((a: any) => `${a.task} — ${a.owner || "unassigned"}${a.due_date ? ` (${a.due_date})` : ""}`)} />
          </div>
          {d.crm_impact && <div className="text-[11px] text-cyan-200">CRM impact: {d.crm_impact}</div>}
        </Shell>
      );
    case "draft_campaign":
      return (
        <Shell icon={Megaphone} title={`Campaign draft · ${d.name || ""}`}>
          <div className="text-xs font-semibold text-white">{d.subject}</div>
          <div className="text-[11px] text-slate-300 whitespace-pre-wrap leading-relaxed">{d.body_text}</div>
          {d.x_post && <div className="text-[11px] text-sky-200"><b>X:</b> {d.x_post}</div>}
          {d.instagram_caption && <div className="text-[11px] text-fuchsia-200 whitespace-pre-wrap"><b>Instagram:</b> {d.instagram_caption}</div>}
          {onFollowUp && (
            <button onClick={() => onFollowUp("Create this campaign")} className="px-3 py-1.5 rounded-lg bg-fuchsia-600/20 hover:bg-fuchsia-600/30 border border-fuchsia-500/30 text-fuchsia-200 text-[11px] font-semibold cursor-pointer">
              Save as campaign draft
            </button>
          )}
        </Shell>
      );
    default:
      return null;
  }
}

const ANALYSIS = new Set(["score_lead", "assess_deal_risk", "detect_churn_risk", "draft_email", "summarize_meeting", "draft_campaign"]);

/** Rich cards for the steps of one assistant message: analysis output + confirmations of executed changes. */
export function StepCards({ steps, onFollowUp }: { steps: AgentStep[]; onFollowUp?: (t: string) => void }) {
  const analysis = steps.filter((s) => s.kind === "tool" && s.status === "done" && s.result && ANALYSIS.has(s.name));
  const done = steps.filter((s) => s.kind === "tool" && (s.risk === "write" || s.risk === "external") && s.approved);
  return (
    <>
      {analysis.map((s) => (
        <Analysis key={s.id} step={s} onFollowUp={onFollowUp} />
      ))}
      {done.map((s) => (
        <div
          key={s.id}
          className={`rounded-xl border p-3 flex items-start gap-2 ${
            s.status === "error" ? "border-rose-500/30 bg-rose-500/5" : "border-emerald-500/25 bg-emerald-500/5"
          }`}
        >
          {s.status === "error" ? (
            <AlertTriangle className="w-4 h-4 text-rose-400 shrink-0 mt-0.5" />
          ) : (
            <CheckCircle2 className="w-4 h-4 text-emerald-400 shrink-0 mt-0.5" />
          )}
          <div className="space-y-1.5 min-w-0">
            <div className={`text-xs font-medium ${s.status === "error" ? "text-rose-200" : "text-emerald-100"}`}>{s.summary}</div>
            {s.entities && s.entities.length > 0 && <EntityChips entities={s.entities} />}
          </div>
        </div>
      ))}
    </>
  );
}
