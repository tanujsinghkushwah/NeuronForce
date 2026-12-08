"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  AlertTriangle,
  Bot,
  Check,
  CheckCircle2,
  Copy,
  History,
  Loader2,
  MessageSquarePlus,
  RotateCw,
  Send,
  Sparkles,
  Square,
  Terminal,
  Trash2,
  User as UserIcon,
  XCircle,
} from "lucide-react";
import {
  AgentStatus,
  ApprovalDecision,
  ChatItem,
  PendingRequest,
  ThreadSummary,
} from "../../types/agent";
import MarkdownRenderer from "./MarkdownRenderer";
import ApprovalCard from "./ApprovalCard";
import InputRequestCard from "./InputRequestCard";
import { EntityChips, StepCards } from "./ResultCards";

interface Props {
  items: ChatItem[];
  status: AgentStatus;
  pending: PendingRequest | null;
  onSend: (text: string) => void;
  onAnswer: (answers: Record<string, any>) => void;
  onDecide: (decisions: ApprovalDecision[]) => void;
  onCancelPending: () => void;
  onStop: () => void;
  onRetry: () => void;
  onNewChat: () => void;
  selectedTurn: number | null;
  onSelectTurn: (turn: number) => void;
  threads: ThreadSummary[];
  activeThreadId: string | null;
  onOpenThread: (id: string) => void;
  onDeleteThread: (id: string) => void;
  modelName: string;
  aiEnabled: boolean;
  initialInput?: string;
}

const QUICK_PROMPTS = [
  { label: "💼 Biggest open deals", prompt: "What are my 5 biggest open deals?" },
  { label: "🎫 SLA breaches", prompt: "Which open tickets have breached their SLA?" },
  { label: "📅 This week", prompt: "What meetings do I have in the next 7 days?" },
  { label: "➕ New deal", prompt: "Create a deal for Acme Corp" },
  { label: "🗓️ Book a demo", prompt: "Schedule a demo with Sarah Chen" },
  { label: "✉️ Email a contact", prompt: "Draft and send a follow-up email to Sarah Chen" },
  { label: "🛡️ Deal risk", prompt: "How risky is the TechCorp deal?" },
  { label: "⚠️ Churn", prompt: "Which customer accounts look at risk of churn?" },
  { label: "🕘 Contact history", prompt: "What happened with Sarah Chen in the last 30 days?" },
];

const EMPTY_STATE_CARDS = [
  { title: "🔎 Ask anything about your CRM", hint: "Deals, contacts, tickets, calendar, activity", prompt: "Show deals in negotiation over $200k closing this quarter" },
  { title: "⚡ Get things done", hint: "I’ll ask for what’s missing and show you every change first", prompt: "Create a deal for Acme Corp" },
  { title: "🧠 Analyse", hint: "Lead scores, deal risk, churn, meeting notes", prompt: "Score Sarah Chen as a lead" },
  { title: "🔗 Chain steps", hint: "Look up, decide, then act in one request", prompt: "Find my riskiest open deal and draft an email to its main contact" },
];

function CopyButton({ text }: { text: string }) {
  const [copied, setCopied] = useState(false);
  return (
    <button
      onClick={() => {
        navigator.clipboard?.writeText(text);
        setCopied(true);
        setTimeout(() => setCopied(false), 1500);
      }}
      className="flex items-center gap-1 text-slate-400 hover:text-slate-200 cursor-pointer"
    >
      {copied ? <Check className="w-3 h-3 text-emerald-400" /> : <Copy className="w-3 h-3" />}
      {copied ? "Copied" : "Copy"}
    </button>
  );
}

function ToolPill({ name, status, ms }: { name: string; status: string; ms?: number }) {
  const running = status === "running";
  const bad = status === "error" || status === "declined";
  return (
    <span
      className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full border text-[10px] font-mono ${
        running
          ? "border-cyan-500/40 text-cyan-300 bg-cyan-500/10"
          : bad
            ? "border-rose-500/30 text-rose-300 bg-rose-500/10"
            : "border-emerald-500/25 text-emerald-300 bg-emerald-500/5"
      }`}
    >
      {running ? <Loader2 className="w-2.5 h-2.5 animate-spin" /> : bad ? <XCircle className="w-2.5 h-2.5" /> : <CheckCircle2 className="w-2.5 h-2.5" />}
      {name}
      {!running && ms !== undefined && <span className="opacity-60">{ms}ms</span>}
    </span>
  );
}

export default function AgentChatStudio(p: Props) {
  const [input, setInput] = useState(p.initialInput || "");
  const [showHistory, setShowHistory] = useState(false);
  const scrollRef = useRef<HTMLDivElement>(null);
  const busy = p.status === "streaming";

  useEffect(() => {
    if (p.initialInput) setInput(p.initialInput);
  }, [p.initialInput]);

  useEffect(() => {
    const el = scrollRef.current;
    if (!el) return;
    requestAnimationFrame(() => el.scrollTo({ top: el.scrollHeight, behavior: "smooth" }));
  }, [p.items, p.pending]);

  const lastAssistantId = useMemo(() => [...p.items].reverse().find((i) => i.role === "assistant")?.id, [p.items]);

  const submit = (e?: React.FormEvent) => {
    e?.preventDefault();
    const t = input.trim();
    if (!t || busy) return;
    setInput("");
    p.onSend(t);
  };

  return (
    <div className="agent-studio-pane flex flex-col h-full min-h-0 bg-[#080d1a] border border-indigo-500/20 rounded-2xl overflow-hidden shadow-xl">
      {/* Header */}
      <div className="agent-studio-header p-4 px-5 border-b border-white/10 bg-slate-900/80 flex items-center justify-between gap-2 shrink-0 relative">
        <div className="flex items-center gap-2.5 min-w-0">
          <div className="w-7 h-7 rounded-lg bg-gradient-to-tr from-indigo-600 to-cyan-500 flex items-center justify-center text-white shadow-md shadow-indigo-600/30 shrink-0">
            <Sparkles className="w-3.5 h-3.5" />
          </div>
          <div className="min-w-0">
            <div className="flex items-center gap-2">
              <h4 className="text-xs font-bold text-white uppercase tracking-wider truncate">NeuronForce AI Assistant</h4>
              <span
                className={`text-[10px] px-2 py-0.5 rounded-full font-mono border flex items-center gap-1 ${
                  p.aiEnabled
                    ? "bg-emerald-500/10 text-emerald-400 border-emerald-500/20"
                    : "bg-rose-500/10 text-rose-300 border-rose-500/30"
                }`}
              >
                <span className={`w-1.5 h-1.5 rounded-full ${p.aiEnabled ? "bg-emerald-400 animate-pulse" : "bg-rose-400"}`} />
                {p.aiEnabled ? "Live" : "No API key"}
              </span>
            </div>
            <div className="text-[11px] text-slate-400 flex items-center gap-1.5 mt-0.5 font-mono">
              <Terminal className="w-3 h-3 text-cyan-400" />
              <span className="text-indigo-300 font-semibold truncate">{p.modelName}</span>
            </div>
          </div>
        </div>

        <div className="flex items-center gap-1.5 shrink-0">
          <button
            onClick={() => setShowHistory((v) => !v)}
            className="px-2 py-1.5 text-slate-300 hover:text-white hover:bg-white/10 rounded-lg transition-colors cursor-pointer text-[11px] flex items-center gap-1"
            title="Conversation history"
          >
            <History className="w-3.5 h-3.5" />
            <span className="hidden sm:inline">History</span>
          </button>
          <button
            onClick={() => {
              setShowHistory(false);
              p.onNewChat();
            }}
            className="px-2 py-1.5 text-indigo-300 hover:text-white hover:bg-indigo-600/30 rounded-lg transition-colors cursor-pointer text-[11px] flex items-center gap-1"
            title="Start a new conversation"
          >
            <MessageSquarePlus className="w-3.5 h-3.5" />
            <span className="hidden sm:inline">New chat</span>
          </button>
        </div>

        {showHistory && (
          <div className="absolute right-4 top-full mt-1 w-80 max-h-80 overflow-y-auto z-20 rounded-xl border border-white/15 bg-slate-950 shadow-2xl">
            {p.threads.length === 0 ? (
              <div className="p-4 text-xs text-slate-400">No saved conversations yet.</div>
            ) : (
              p.threads.map((t) => (
                <div
                  key={t.id}
                  className={`group flex items-center gap-2 px-3 py-2.5 border-b border-white/5 last:border-0 cursor-pointer hover:bg-white/5 ${
                    t.id === p.activeThreadId ? "bg-indigo-500/10" : ""
                  }`}
                  onClick={() => {
                    setShowHistory(false);
                    p.onOpenThread(t.id);
                  }}
                >
                  <div className="min-w-0 flex-1">
                    <div className="text-xs font-semibold text-slate-100 truncate">{t.title}</div>
                    <div className="text-[10px] text-slate-500 truncate">
                      {t.turn_count} message{t.turn_count === 1 ? "" : "s"}
                      {t.last_message_preview ? ` · ${t.last_message_preview}` : ""}
                    </div>
                  </div>
                  <button
                    onClick={(e) => {
                      e.stopPropagation();
                      p.onDeleteThread(t.id);
                    }}
                    className="p-1 rounded-md text-slate-500 hover:text-rose-400 hover:bg-rose-500/10 opacity-0 group-hover:opacity-100 cursor-pointer"
                    title="Delete conversation"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              ))
            )}
          </div>
        )}
      </div>

      {/* Quick prompts */}
      <div className="agent-quick-prompts p-2.5 px-4 bg-slate-950/70 border-b border-white/5 overflow-x-auto flex items-center gap-2 scrollbar-none shrink-0">
        <span className="text-[10px] uppercase font-bold text-slate-400 shrink-0">Try:</span>
        {QUICK_PROMPTS.map((qp) => (
          <button
            key={qp.label}
            onClick={() => setInput(qp.prompt)}
            className="agent-quick-prompt-btn text-[11px] px-2.5 py-1 rounded-full bg-white/5 hover:bg-indigo-600/20 hover:text-indigo-300 hover:border-indigo-500/30 border border-white/10 text-slate-300 whitespace-nowrap transition-all cursor-pointer shrink-0"
          >
            {qp.label}
          </button>
        ))}
      </div>

      {/* Conversation */}
      <div ref={scrollRef} className="agent-chat-timeline flex-1 min-h-0 p-5 overflow-y-auto space-y-4">
        {p.items.length === 0 ? (
          <div className="h-full flex flex-col items-center justify-center text-center p-6 space-y-3">
            <div className="agent-empty-icon w-12 h-12 rounded-2xl bg-indigo-500/10 border border-indigo-500/20 flex items-center justify-center">
              <Bot className="w-6 h-6 text-cyan-400" />
            </div>
            <h5 className="text-sm font-bold text-white">What would you like to do?</h5>
            <p className="text-xs text-slate-400 max-w-sm leading-relaxed">
              Ask about your pipeline, contacts, tickets or calendar, or give me a task. When I need details I’ll offer
              choices, and I always show changes for approval before making them.
            </p>
            <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 max-w-lg w-full pt-2">
              {EMPTY_STATE_CARDS.map((c) => (
                <button
                  key={c.title}
                  onClick={() => p.onSend(c.prompt)}
                  className="agent-sample-btn p-2.5 rounded-xl bg-slate-900/80 border border-white/10 hover:border-indigo-500/40 text-left text-xs text-slate-300 transition-colors cursor-pointer group"
                >
                  <div className="font-semibold text-white group-hover:text-indigo-300">{c.title}</div>
                  <div className="text-[10px] text-slate-500">{c.hint}</div>
                </button>
              ))}
            </div>
          </div>
        ) : (
          p.items.map((m) => {
            if (m.role === "user") {
              return (
                <div key={m.id} className="flex flex-col items-end">
                  <div className="flex items-start gap-3 max-w-[92%] flex-row-reverse">
                    <div className="w-7 h-7 rounded-lg flex items-center justify-center shrink-0 bg-indigo-600 text-white">
                      <UserIcon className="w-3.5 h-3.5" />
                    </div>
                    <div className="agent-message-bubble p-3.5 rounded-2xl rounded-tr-none text-xs leading-relaxed bg-indigo-600 text-white whitespace-pre-wrap">
                      {m.text}
                    </div>
                  </div>
                </div>
              );
            }

            const toolSteps = m.steps.filter((s) => s.kind === "tool" || s.kind === "approval");
            const entities = m.steps.flatMap((s) => s.entities || []);
            const thinking = m.streaming && !m.text;
            const isLast = m.id === lastAssistantId;
            const selected = p.selectedTurn === m.turn;
            return (
              <div key={m.id} className="flex flex-col items-start">
                <div className="flex items-start gap-3 max-w-[96%] w-full">
                  <div
                    className={`w-7 h-7 rounded-lg flex items-center justify-center shrink-0 bg-gradient-to-tr from-cyan-600 to-indigo-600 text-white shadow-sm ${
                      m.streaming ? "animate-pulse" : ""
                    }`}
                  >
                    <Bot className="w-3.5 h-3.5" />
                  </div>

                  <div className="flex flex-col space-y-2 min-w-0 flex-1">
                    {toolSteps.length > 0 && (
                      <div className="flex flex-wrap gap-1.5">
                        {toolSteps.map((s) => (
                          <ToolPill key={s.id} name={s.name} status={s.status} ms={s.latency_ms} />
                        ))}
                      </div>
                    )}

                    {(m.text || thinking) && (
                      <div className="agent-message-bubble p-4 rounded-2xl rounded-tl-none text-xs leading-relaxed bg-slate-900/90 border border-indigo-500/20 text-slate-200 shadow-md">
                        {thinking ? (
                          <div className="flex items-center gap-2 text-cyan-300">
                            <Loader2 className="w-3.5 h-3.5 animate-spin" />
                            <span>{toolSteps.some((s) => s.status === "running") ? "Working on it…" : "Thinking…"}</span>
                          </div>
                        ) : (
                          <>
                            <MarkdownRenderer content={m.text} />
                            {m.streaming && <span className="inline-block w-1.5 h-3.5 ml-0.5 bg-cyan-400 animate-pulse align-middle" />}
                          </>
                        )}
                      </div>
                    )}

                    <StepCards steps={m.steps} onFollowUp={isLast && !busy ? p.onSend : undefined} />

                    {m.resolved?.map((r, i) => (
                      <div key={i} className="text-[11px] text-slate-400 flex items-center gap-1.5">
                        <CheckCircle2 className="w-3 h-3 text-indigo-400" />
                        {r.summary}
                      </div>
                    ))}

                    {!m.streaming && entities.length > 0 && m.text && <EntityChips entities={entities} />}

                    {m.error && (
                      <div className="rounded-xl border border-rose-500/30 bg-rose-500/10 p-3 flex items-start gap-2 text-xs text-rose-200">
                        <AlertTriangle className="w-4 h-4 text-rose-400 shrink-0 mt-0.5" />
                        <div className="flex-1">
                          <div className="font-semibold">Something went wrong</div>
                          <div className="text-rose-300/90 mt-0.5">{m.error.message}</div>
                        </div>
                        {m.error.retryable !== false && isLast && (
                          <button
                            onClick={p.onRetry}
                            className="px-2.5 py-1 rounded-lg bg-rose-500/20 hover:bg-rose-500/30 border border-rose-500/30 text-rose-100 font-semibold flex items-center gap-1 cursor-pointer"
                          >
                            <RotateCw className="w-3 h-3" /> Retry
                          </button>
                        )}
                      </div>
                    )}

                    {isLast && p.pending?.type === "input_required" && (
                      <InputRequestCard
                        key={p.pending.call_id}
                        request={p.pending.request}
                        disabled={busy}
                        onSubmit={p.onAnswer}
                        onCancel={p.onCancelPending}
                      />
                    )}
                    {isLast && p.pending?.type === "approval_required" && (
                      <ApprovalCard
                        key={p.pending.actions.map((a) => a.id).join(",")}
                        actions={p.pending.actions}
                        disabled={busy}
                        onDecide={p.onDecide}
                      />
                    )}

                    {!m.streaming && (m.telemetry || m.steps.length > 0) && (
                      <div className="flex items-center gap-2.5 px-1 text-[10px] text-slate-400 font-mono flex-wrap">
                        {m.telemetry && (
                          <>
                            <span className="text-cyan-400">{(m.telemetry.latency_ms / 1000).toFixed(1)}s</span>
                            <span>·</span>
                            <span>{(m.telemetry.input_tokens + m.telemetry.output_tokens).toLocaleString()} tokens</span>
                            <span>·</span>
                            <span className="text-emerald-400" title={m.telemetry.cost_estimated ? "Estimated from token usage" : "Reported by provider"}>
                              {m.telemetry.cost_estimated ? "~" : ""}${m.telemetry.cost_usd.toFixed(4)}
                            </span>
                            <span>·</span>
                          </>
                        )}
                        <button
                          onClick={() => p.onSelectTurn(m.turn)}
                          className={`underline cursor-pointer ${selected ? "text-cyan-300" : "text-indigo-400 hover:text-indigo-300"}`}
                        >
                          {selected ? "Showing steps →" : `View steps (${m.steps.length})`}
                        </button>
                        {m.text && (
                          <>
                            <span>·</span>
                            <CopyButton text={m.text} />
                          </>
                        )}
                      </div>
                    )}
                  </div>
                </div>
              </div>
            );
          })
        )}
      </div>

      {/* Input */}
      <form onSubmit={submit} className="agent-input-bar p-3.5 px-4 bg-slate-900/90 border-t border-white/10 flex items-center gap-2 shrink-0">
        <textarea
          value={input}
          onChange={(e) => setInput(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              submit();
            }
          }}
          placeholder={
            p.status === "awaiting_approval"
              ? "Approve or reject above, or type something else…"
              : p.status === "awaiting_input"
                ? "Pick an option above, or type a new request…"
                : "Ask about your CRM or give me a task…"
          }
          rows={1}
          className="agent-input-textarea flex-1 bg-slate-950/80 border border-white/10 rounded-xl px-3.5 py-2.5 text-xs text-white placeholder-slate-500 focus:outline-none focus:border-indigo-500 resize-none font-sans"
        />
        {busy ? (
          <button
            type="button"
            onClick={p.onStop}
            className="px-4 py-2.5 rounded-xl bg-rose-600/80 hover:bg-rose-500 text-white text-xs font-bold transition-all cursor-pointer shrink-0 flex items-center gap-1.5 active:scale-95"
          >
            <Square className="w-3.5 h-3.5 fill-current" />
            <span>Stop</span>
          </button>
        ) : (
          <button
            type="submit"
            disabled={!input.trim()}
            className="px-4 py-2.5 rounded-xl bg-gradient-to-r from-indigo-600 to-cyan-500 hover:from-indigo-500 hover:to-cyan-400 text-white text-xs font-bold shadow-md shadow-indigo-600/30 transition-all cursor-pointer disabled:opacity-40 disabled:cursor-not-allowed shrink-0 flex items-center gap-1.5 active:scale-95"
          >
            <span>Send</span>
            <Send className="w-3.5 h-3.5" />
          </button>
        )}
      </form>
    </div>
  );
}
