"use client";

import React, { useMemo, useState } from "react";
import {
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  CircleDashed,
  Database,
  HelpCircle,
  Loader2,
  Mail,
  PencilLine,
  ShieldCheck,
  Sparkles,
  Workflow,
  XCircle,
} from "lucide-react";
import { AgentCapabilities, AgentStatus, AgentStep, AgentTelemetry } from "../../types/agent";

interface Props {
  steps: AgentStep[];
  telemetry?: AgentTelemetry;
  status: AgentStatus;
  capabilities: AgentCapabilities | null;
  turnLabel?: string;
}

const pretty = (s: string) => s.replace(/_/g, " ");

function StepIcon({ step }: { step: AgentStep }) {
  const cls = "w-4 h-4";
  if (step.status === "running") return <Loader2 className={`${cls} animate-spin text-cyan-400`} />;
  if (step.status === "error" || step.status === "declined") return <XCircle className={`${cls} text-rose-400`} />;
  if (step.kind === "llm") return <Sparkles className={`${cls} text-indigo-400`} />;
  if (step.kind === "input") return <HelpCircle className={`${cls} text-indigo-300`} />;
  if (step.kind === "approval") return <ShieldCheck className={`${cls} text-amber-300`} />;
  if (step.risk === "external") return <Mail className={`${cls} text-cyan-300`} />;
  if (step.risk === "write") return <PencilLine className={`${cls} text-amber-300`} />;
  return <Database className={`${cls} text-emerald-400`} />;
}

function StepRow({ step, last }: { step: AgentStep; last: boolean }) {
  const [open, setOpen] = useState(false);
  const hasDetail = !!(step.args && Object.keys(step.args).length) || step.result || step.summary;
  return (
    <div className="relative pl-8">
      {!last && <div className="absolute left-[15px] top-8 bottom-[-12px] w-px bg-white/10" />}
      <div
        className={`absolute left-1.5 top-2 w-[18px] h-[18px] rounded-full bg-slate-950 flex items-center justify-center ${
          step.status === "running" ? "ring-2 ring-cyan-500/40" : ""
        }`}
      >
        <StepIcon step={step} />
      </div>
      <button
        onClick={() => hasDetail && setOpen((o) => !o)}
        className={`w-full text-left rounded-xl border px-3 py-2 transition-colors ${
          step.status === "running"
            ? "border-cyan-500/40 bg-cyan-500/5"
            : step.status === "error" || step.status === "declined"
              ? "border-rose-500/30 bg-rose-500/5"
              : "border-white/10 bg-slate-900/60 hover:border-indigo-500/30"
        } ${hasDetail ? "cursor-pointer" : "cursor-default"}`}
      >
        <div className="flex items-center gap-2 text-xs">
          <span className="font-semibold text-white capitalize">
            {step.kind === "llm" ? step.name : pretty(step.name)}
          </span>
          {step.risk && step.risk !== "read" && (
            <span className={`px-1.5 py-px rounded text-[9px] font-bold uppercase ${step.risk === "external" ? "bg-cyan-500/15 text-cyan-300" : "bg-amber-500/15 text-amber-300"}`}>
              {step.risk === "external" ? "external" : "write"}
            </span>
          )}
          <span className="ml-auto text-[10px] font-mono text-slate-400">
            {step.status === "running" ? "running…" : step.latency_ms !== undefined ? `${step.latency_ms}ms` : ""}
          </span>
          {hasDetail && (open ? <ChevronDown className="w-3 h-3 text-slate-500" /> : <ChevronRight className="w-3 h-3 text-slate-500" />)}
        </div>
        {step.summary && <div className="text-[11px] text-slate-400 mt-0.5 leading-snug">{step.summary}</div>}
        {step.kind === "llm" && step.tokens_in !== undefined && (
          <div className="text-[10px] font-mono text-slate-500 mt-0.5">
            {step.tokens_in.toLocaleString()} in · {(step.tokens_out || 0).toLocaleString()} out
          </div>
        )}
        {open && (
          <div className="mt-2 space-y-1.5">
            {step.args && Object.keys(step.args).length > 0 && (
              <div>
                <div className="text-[9px] uppercase font-bold text-slate-500">Arguments</div>
                <pre className="text-[10px] text-cyan-200 bg-black/50 rounded-lg p-2 overflow-x-auto max-h-32">{JSON.stringify(step.args, null, 2)}</pre>
              </div>
            )}
            {step.result && (
              <div>
                <div className="text-[9px] uppercase font-bold text-slate-500">Result</div>
                <pre className="text-[10px] text-emerald-200 bg-black/50 rounded-lg p-2 overflow-x-auto max-h-40">{JSON.stringify(step.result, null, 2)}</pre>
              </div>
            )}
          </div>
        )}
      </button>
    </div>
  );
}

export default function AgentTimeline({ steps, telemetry, status, capabilities, turnLabel }: Props) {
  const used = useMemo(() => new Set(steps.filter((s) => s.kind === "tool").map((s) => s.name)), [steps]);
  const running = status === "streaming";

  return (
    <div className="agent-flow-pane flex flex-col h-full min-h-0 bg-[#080d1a] border border-cyan-500/20 rounded-2xl overflow-hidden shadow-xl">
      <div className="p-4 px-5 border-b border-white/10 bg-slate-900/80 flex items-center gap-2.5 shrink-0">
        <div className="w-7 h-7 rounded-lg bg-gradient-to-tr from-cyan-600 to-indigo-600 flex items-center justify-center text-white shadow-md">
          <Workflow className="w-3.5 h-3.5" />
        </div>
        <div className="flex-1 min-w-0">
          <div className="flex items-center gap-2">
            <h4 className="text-xs font-bold text-white uppercase tracking-wider">Agent Execution</h4>
            {running && (
              <span className="text-[10px] px-2 py-0.5 rounded-full bg-cyan-500/10 text-cyan-300 border border-cyan-500/30 flex items-center gap-1">
                <span className="w-1.5 h-1.5 rounded-full bg-cyan-400 animate-pulse" /> Live
              </span>
            )}
            {status === "awaiting_approval" && (
              <span className="text-[10px] px-2 py-0.5 rounded-full bg-amber-500/10 text-amber-300 border border-amber-500/30">Awaiting approval</span>
            )}
            {status === "awaiting_input" && (
              <span className="text-[10px] px-2 py-0.5 rounded-full bg-indigo-500/10 text-indigo-300 border border-indigo-500/30">Awaiting your choice</span>
            )}
          </div>
          <div className="text-[11px] text-slate-400 mt-0.5">{turnLabel || "Every model call and tool call, as it happens"}</div>
        </div>
      </div>

      <div className="flex-1 min-h-0 overflow-y-auto p-4 space-y-3">
        {steps.length === 0 ? (
          <div className="h-40 flex flex-col items-center justify-center text-center text-slate-500 gap-2">
            <CircleDashed className="w-6 h-6" />
            <div className="text-xs max-w-[16rem]">Send a message and the real steps the agent takes will appear here, live.</div>
          </div>
        ) : (
          <div className="space-y-3">
            {steps.map((s, i) => (
              <StepRow key={s.id} step={s} last={i === steps.length - 1} />
            ))}
          </div>
        )}

        {telemetry && steps.length > 0 && (
          <div className="grid grid-cols-4 gap-2 p-3 rounded-xl bg-slate-900/70 border border-white/10 text-center">
            {[
              ["Latency", `${(telemetry.latency_ms / 1000).toFixed(1)}s`, "text-cyan-300"],
              ["LLM calls", String(telemetry.llm_calls), "text-indigo-300"],
              ["Tool calls", String(telemetry.tool_calls), "text-emerald-300"],
              ["Cost", `${telemetry.cost_estimated ? "~" : ""}$${telemetry.cost_usd.toFixed(4)}`, "text-amber-300"],
            ].map(([k, v, tone]) => (
              <div key={k}>
                <div className="text-[9px] uppercase tracking-wider text-slate-500 font-bold">{k}</div>
                <div className={`text-xs font-mono font-bold ${tone}`}>{v}</div>
              </div>
            ))}
          </div>
        )}

        {/* What the agent can do (from the tool registry) */}
        {capabilities && (
          <div className="pt-2">
            <div className="flex items-center justify-between mb-2">
              <div className="text-[10px] uppercase tracking-wider font-bold text-slate-500">Capabilities · {capabilities.tool_count} tools</div>
              <div className="flex items-center gap-2 text-[9px] text-slate-500">
                <span className="flex items-center gap-1"><span className="w-1.5 h-1.5 rounded-full bg-slate-500" />read</span>
                <span className="flex items-center gap-1"><span className="w-1.5 h-1.5 rounded-full bg-amber-400" />needs approval</span>
              </div>
            </div>
            <div className="space-y-2">
              {capabilities.domains.map((d) => (
                <div key={d.domain} className="rounded-xl border border-white/5 bg-slate-950/50 p-2.5">
                  <div className="text-[10px] font-bold uppercase text-slate-400 mb-1.5 capitalize">{d.domain}</div>
                  <div className="flex flex-wrap gap-1">
                    {d.tools.map((t) => (
                      <span
                        key={t.name}
                        title={t.summary}
                        className={`inline-flex items-center gap-1 px-1.5 py-0.5 rounded-md text-[10px] font-mono border transition-colors ${
                          used.has(t.name)
                            ? "border-indigo-400 bg-indigo-500/20 text-indigo-100"
                            : "border-white/10 text-slate-400"
                        }`}
                      >
                        {t.risk !== "read" && (
                          <span className={`w-1.5 h-1.5 rounded-full ${t.risk === "external" ? "bg-cyan-400" : "bg-amber-400"}`} />
                        )}
                        {t.name}
                      </span>
                    ))}
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
