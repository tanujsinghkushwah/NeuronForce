"use client";

import React, { useMemo, useState } from "react";
import {
  BarChart3,
  Brain,
  CalendarDays,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Code2,
  Database,
  FilePen,
  HelpCircle,
  History,
  Loader2,
  Mail,
  Megaphone,
  MessageSquare,
  PencilLine,
  Search,
  ShieldCheck,
  Sparkles,
  Ticket,
  UserRound,
  Workflow,
  XCircle,
} from "lucide-react";
import { AgentStep, AgentTelemetry } from "../../types/agent";
import { EntityChips } from "./ResultCards";

type IconT = React.ComponentType<{ className?: string }>;

/** Plain-language names for tools, so the flow reads like what happened, not like an API trace. */
const TOOL_META: Record<string, { label: string; icon: IconT }> = {
  search_entities: { label: "Search records", icon: Search },
  query_deals: { label: "Find deals", icon: Database },
  get_deal: { label: "Open deal", icon: Database },
  pipeline_summary: { label: "Pipeline summary", icon: BarChart3 },
  create_deal: { label: "Create deal", icon: PencilLine },
  update_deal: { label: "Update deal", icon: PencilLine },
  query_contacts: { label: "Find contacts", icon: UserRound },
  get_contact: { label: "Open contact", icon: UserRound },
  create_contact: { label: "Create contact", icon: PencilLine },
  update_contact: { label: "Update contact", icon: PencilLine },
  list_events: { label: "Check calendar", icon: CalendarDays },
  schedule_meeting: { label: "Schedule meeting", icon: CalendarDays },
  update_meeting: { label: "Reschedule meeting", icon: CalendarDays },
  cancel_meeting: { label: "Cancel meeting", icon: CalendarDays },
  query_tickets: { label: "Find tickets", icon: Ticket },
  get_ticket: { label: "Open ticket", icon: Ticket },
  update_ticket: { label: "Update ticket", icon: Ticket },
  add_ticket_reply: { label: "Reply to ticket", icon: Ticket },
  get_timeline: { label: "Activity history", icon: History },
  query_tasks: { label: "Find tasks", icon: CheckCircle2 },
  create_task: { label: "Create task", icon: PencilLine },
  log_activity: { label: "Log activity", icon: PencilLine },
  query_campaigns: { label: "Find campaigns", icon: Megaphone },
  create_campaign: { label: "Create campaign", icon: Megaphone },
  draft_campaign: { label: "Draft campaign", icon: Megaphone },
  send_email: { label: "Send email", icon: Mail },
  draft_email: { label: "Draft email", icon: FilePen },
  score_lead: { label: "Score lead", icon: Brain },
  assess_deal_risk: { label: "Assess deal risk", icon: Brain },
  detect_churn_risk: { label: "Churn scan", icon: Brain },
  summarize_meeting: { label: "Summarize notes", icon: Brain },
  ask_user: { label: "Asked you", icon: HelpCircle },
};

const prettify = (s: string) => s.replace(/_/g, " ").replace(/^\w/, (c) => c.toUpperCase());
export const stepLabel = (s: AgentStep) => (s.kind === "approval" ? "Declined by you" : TOOL_META[s.name]?.label || prettify(s.name));
const stepIcon = (s: AgentStep): IconT => (s.kind === "approval" ? ShieldCheck : TOOL_META[s.name]?.icon || Database);

type Tone = "running" | "done" | "error" | "declined" | "input";
const toneOf = (s: AgentStep): Tone =>
  s.status === "running"
    ? "running"
    : s.kind === "approval" || s.status === "declined"
      ? "declined"
      : s.status === "error"
        ? "error"
        : s.kind === "input"
          ? "input"
          : "done";

const TONE: Record<Tone, string> = {
  running: "border-info/30 bg-info/10 text-info ring-2 ring-info/25",
  done: "border-line bg-surface text-fg",
  error: "border-crit/30 bg-crit/10 text-crit",
  declined: "border-line bg-surface-2 text-fg-muted",
  input: "border-accent/30 bg-accent/10 text-accent",
};
const ICON_TONE: Record<Tone, string> = {
  running: "text-info",
  done: "text-ok",
  error: "text-crit",
  declined: "text-fg-muted",
  input: "text-accent",
};

const DOT: Record<Tone, string> = {
  running: "bg-info animate-pulse",
  done: "bg-ok",
  error: "bg-crit",
  declined: "bg-fg-subtle",
  input: "bg-accent",
};

/** Steps between two model calls ran as one batch (parallel). LLM steps themselves are plumbing, not nodes. */
function toStages(steps: AgentStep[]): AgentStep[][] {
  const stages: AgentStep[][] = [];
  let cur: AgentStep[] = [];
  for (const s of steps) {
    if (s.kind === "llm") {
      if (cur.length) stages.push(cur);
      cur = [];
    } else {
      cur.push(s);
    }
  }
  if (cur.length) stages.push(cur);
  return stages;
}

function Connector({ active }: { active?: boolean }) {
  return (
    <div className="flex items-center shrink-0 self-center" aria-hidden>
      <div className={`h-px w-5 sm:w-7 ${active ? "bg-info animate-pulse" : "bg-line-strong"}`} />
      <div
        className={`w-0 h-0 border-y-[4px] border-y-transparent border-l-[6px] ${active ? "border-l-info" : "border-l-line-strong"}`}
      />
    </div>
  );
}

function Terminal({ icon: Icon, label, tone }: { icon: IconT; label: string; tone: "start" | "answer" | "running" | "error" }) {
  const cls =
    tone === "start"
      ? "border-line bg-surface-2 text-fg-muted"
      : tone === "running"
        ? "border-info/30 bg-info/10 text-info"
        : tone === "error"
          ? "border-crit/30 bg-crit/10 text-crit"
          : "border-ok/30 bg-ok/10 text-ok";
  return (
    <div className={`agent-flow-terminal shrink-0 self-center inline-flex items-center gap-1.5 rounded-full border px-3 py-1.5 text-[11px] font-semibold ${cls}`}>
      {tone === "running" ? <Loader2 className="w-3 h-3 animate-spin" /> : <Icon className="w-3 h-3" />}
      {label}
    </div>
  );
}

function Node({ step, selected, onSelect }: { step: AgentStep; selected: boolean; onSelect: () => void }) {
  const tone = toneOf(step);
  const needsApproval = step.risk === "write" || step.risk === "external";
  return (
    <button
      type="button"
      onClick={onSelect}
      title={step.summary || stepLabel(step)}
      className={`agent-flow-node group relative w-44 text-left rounded-xl border px-2.5 py-2 transition-all cursor-pointer hover:border-accent/30 ${TONE[tone]} ${
        selected ? "ring-2 ring-accent/40" : ""
      }`}
    >
      <div className="flex items-center gap-1.5">
        {tone === "running" ? (
          <Loader2 className="w-3.5 h-3.5 animate-spin text-info shrink-0" />
        ) : tone === "error" || tone === "declined" ? (
          <XCircle className={`w-3.5 h-3.5 shrink-0 ${ICON_TONE[tone]}`} />
        ) : (
          React.createElement(stepIcon(step), { className: `w-3.5 h-3.5 shrink-0 ${ICON_TONE[tone]}` })
        )}
        <span className={`text-[11px] font-semibold truncate ${tone === "declined" ? "line-through" : ""}`}>{stepLabel(step)}</span>
        {step.approved && (
          <span title="You approved this" className="ml-auto shrink-0">
            <ShieldCheck className="w-3 h-3 text-warn" />
          </span>
        )}
        {!step.approved && needsApproval && tone !== "declined" && tone !== "error" && (
          <span title="Needs your approval" className="ml-auto w-1.5 h-1.5 rounded-full bg-warn shrink-0" />
        )}
      </div>
      {step.summary && tone !== "input" && (
        <div className="agent-flow-node-sub mt-0.5 text-[10px] leading-snug text-fg-muted line-clamp-2">{step.summary}</div>
      )}
    </button>
  );
}

function Detail({ step, onClose }: { step: AgentStep; onClose: () => void }) {
  const [tech, setTech] = useState(false);
  const hasTech = !!(step.args && Object.keys(step.args).length) || !!step.result;
  return (
    <div className="agent-flow-detail mt-3 rounded-xl border border-line bg-surface p-3 text-xs space-y-2">
      <div className="flex items-start gap-2">
        <div className="min-w-0 flex-1">
          <div className="font-semibold text-fg">{stepLabel(step)}</div>
          {step.summary && <div className="text-fg-muted mt-0.5 leading-relaxed">{step.summary}</div>}
        </div>
        <button onClick={onClose} className="text-fg-subtle hover:text-fg cursor-pointer text-[11px]">
          Close
        </button>
      </div>
      {step.entities && step.entities.length > 0 && <EntityChips entities={step.entities} />}
      {hasTech && (
        <div>
          <button
            onClick={() => setTech((v) => !v)}
            className="flex items-center gap-1 text-[10px] text-fg-subtle hover:text-fg-muted cursor-pointer"
          >
            <Code2 className="w-3 h-3" />
            Technical details
            {tech ? <ChevronDown className="w-3 h-3" /> : <ChevronRight className="w-3 h-3" />}
          </button>
          {tech && (
            <div className="mt-1.5 space-y-1.5">
              <div className="text-[10px] text-fg-subtle font-mono">
                {step.name}
                {step.latency_ms !== undefined ? ` · ${step.latency_ms}ms` : ""}
              </div>
              {step.args && Object.keys(step.args).length > 0 && (
                <pre className="text-[10px] text-info bg-surface-2 rounded-lg p-2 overflow-x-auto max-h-36">
                  {JSON.stringify(step.args, null, 2)}
                </pre>
              )}
              {step.result && (
                <pre className="text-[10px] text-ok bg-surface-2 rounded-lg p-2 overflow-x-auto max-h-44">
                  {JSON.stringify(step.result, null, 2)}
                </pre>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}

interface Props {
  steps: AgentStep[];
  telemetry?: AgentTelemetry;
  streaming?: boolean;
  failed?: boolean;
  waiting?: boolean;
}

/**
 * How the agent handled one request, as a left-to-right graph:
 * request → steps (parallel steps stacked) → answer. Live while running, a one-line summary afterwards.
 */
export default function AgentFlow({ steps, telemetry, streaming, failed, waiting }: Props) {
  const stages = useMemo(() => toStages(steps), [steps]);
  const nodeCount = stages.reduce((n, s) => n + s.length, 0);
  const [open, setOpen] = useState<boolean | null>(null);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [showTech, setShowTech] = useState(false);

  if (nodeCount === 0) return null; // a plain answer needs no diagram

  const expanded = open ?? !!streaming; // live while running, compact afterwards
  const selected = steps.find((s) => s.id === selectedId) || null;
  const errors = steps.filter((s) => s.kind !== "llm" && s.status === "error").length;
  const seconds = telemetry ? `${(telemetry.latency_ms / 1000).toFixed(1)}s` : null;
  const endTone = streaming ? "running" : failed ? "error" : "answer";
  const endLabel = streaming ? "Working" : failed ? "Stopped" : waiting ? "Your turn" : "Answer";

  return (
    <div className="agent-flow rounded-xl border border-line bg-surface">
      <button
        type="button"
        onClick={() => setOpen(!expanded)}
        className="w-full flex items-center gap-2 px-3 py-2 text-[11px] text-fg-muted hover:text-fg cursor-pointer"
      >
        {streaming ? <Loader2 className="w-3.5 h-3.5 animate-spin text-info" /> : <Workflow className="w-3.5 h-3.5 text-accent" />}
        <span className="font-medium">
          {streaming ? "Working on it" : `${nodeCount} step${nodeCount === 1 ? "" : "s"}`}
          {errors > 0 && !streaming && <span className="text-crit"> · {errors} failed</span>}
          {seconds && !streaming && <span className="text-fg-subtle"> · {seconds}</span>}
        </span>
        {/* mini chain preview when collapsed */}
        {!expanded && (
          <span className="flex items-center gap-1 min-w-0 overflow-hidden">
            {stages.flat().slice(0, 6).map((s) => (
              <span key={s.id} className={`w-1.5 h-1.5 rounded-full shrink-0 ${DOT[toneOf(s)]}`} />
            ))}
          </span>
        )}
        <span className="ml-auto flex items-center gap-1 text-fg-subtle">
          {expanded ? "Hide" : "Show how"}
          {expanded ? <ChevronDown className="w-3 h-3" /> : <ChevronRight className="w-3 h-3" />}
        </span>
      </button>

      {expanded && (
        <div className="px-3 pb-3">
          <div className="overflow-x-auto pb-1">
            <div className="flex items-stretch w-max min-w-full py-1">
              <Terminal icon={MessageSquare} label="Request" tone="start" />
              {stages.map((stage, i) => (
                <React.Fragment key={i}>
                  <Connector active={streaming && stage.some((s) => s.status === "running")} />
                  <div className="relative flex flex-col justify-center gap-2 shrink-0">
                    {stage.length > 1 && (
                      <div className="text-[9px] uppercase tracking-wider text-fg-subtle font-semibold text-center -mb-0.5">
                        in parallel
                      </div>
                    )}
                    {stage.map((s) => (
                      <Node key={s.id} step={s} selected={selectedId === s.id} onSelect={() => setSelectedId(selectedId === s.id ? null : s.id)} />
                    ))}
                  </div>
                </React.Fragment>
              ))}
              <Connector active={streaming} />
              <Terminal icon={endTone === "answer" ? (waiting ? HelpCircle : Sparkles) : XCircle} label={endLabel} tone={endTone} />
            </div>
          </div>

          {selected && <Detail key={selected.id} step={selected} onClose={() => setSelectedId(null)} />}

          {telemetry && !streaming && (
            <div className="mt-2 flex items-center gap-2 text-[10px] text-fg-subtle">
              <button onClick={() => setShowTech((v) => !v)} className="flex items-center gap-1 hover:text-fg-muted cursor-pointer">
                <Code2 className="w-3 h-3" /> Run details
              </button>
              {showTech && (
                <span className="font-mono">
                  {telemetry.model} · {telemetry.llm_calls} model call{telemetry.llm_calls === 1 ? "" : "s"} ·{" "}
                  {(telemetry.input_tokens + telemetry.output_tokens).toLocaleString()} tokens ·{" "}
                  {telemetry.cost_estimated ? "~" : ""}${telemetry.cost_usd.toFixed(4)}
                </span>
              )}
            </div>
          )}
        </div>
      )}
    </div>
  );
}
