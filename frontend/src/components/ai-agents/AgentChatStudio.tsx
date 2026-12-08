"use client";

import React, { useEffect, useMemo, useRef, useState } from "react";
import {
  AlertTriangle,
  ArrowUp,
  Check,
  CheckCircle2,
  Copy,
  History,
  ListChecks,
  RotateCw,
  Sparkles,
  Square,
  SquarePen,
  Trash2,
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
import AgentFlow from "./AgentFlow";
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
  threads: ThreadSummary[];
  activeThreadId: string | null;
  onOpenThread: (id: string) => void;
  onDeleteThread: (id: string) => void;
  onOpenLog?: () => void;
  modelName: string;
  aiEnabled: boolean;
}

const SUGGESTIONS = [
  { title: "Biggest open deals", hint: "Ask about your CRM", prompt: "What are my 5 biggest open deals?" },
  { title: "Create a deal for Acme", hint: "I'll ask for what's missing", prompt: "Create a deal for Acme Corp" },
  { title: "Book a demo with Sarah Chen", hint: "Free slots from your calendar", prompt: "Schedule a demo with Sarah Chen" },
  { title: "Which accounts may churn?", hint: "Analysis on real signals", prompt: "Which customer accounts look at risk of churn?" },
  { title: "Tickets past their SLA", hint: "Service queue", prompt: "Which open tickets have breached their SLA?" },
  { title: "Follow up with Sarah by email", hint: "Draft, review, then send", prompt: "Draft and send a follow-up email to Sarah Chen" },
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
      className="flex items-center gap-1 text-fg-subtle hover:text-fg cursor-pointer"
      title="Copy answer"
    >
      {copied ? <Check className="w-3 h-3 text-ok" /> : <Copy className="w-3 h-3" />}
      {copied ? "Copied" : "Copy"}
    </button>
  );
}

function IconButton({ onClick, title, children }: { onClick: () => void; title: string; children: React.ReactNode }) {
  return (
    <button
      onClick={onClick}
      title={title}
      className="agent-header-btn h-8 px-2.5 rounded-lg text-fg-muted hover:text-fg hover:bg-surface-2 transition-colors cursor-pointer text-xs flex items-center gap-1.5"
    >
      {children}
    </button>
  );
}

export default function AgentChatStudio(p: Props) {
  const [input, setInput] = useState("");
  const [showHistory, setShowHistory] = useState(false);
  const scrollRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLTextAreaElement>(null);
  const busy = p.status === "streaming";

  useEffect(() => {
    const el = scrollRef.current;
    if (!el) return;
    requestAnimationFrame(() => el.scrollTo({ top: el.scrollHeight, behavior: "smooth" }));
  }, [p.items, p.pending]);

  // Grow the composer with its content (up to ~6 lines)
  useEffect(() => {
    const el = inputRef.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${Math.min(el.scrollHeight, 160)}px`;
  }, [input]);

  const lastAssistantId = useMemo(() => [...p.items].reverse().find((i) => i.role === "assistant")?.id, [p.items]);

  const submit = (e?: React.FormEvent) => {
    e?.preventDefault();
    const t = input.trim();
    if (!t || busy) return;
    setInput("");
    p.onSend(t);
  };

  return (
    <div className="agent-studio-pane relative flex flex-col h-full min-h-0 bg-surface border border-line rounded-2xl overflow-hidden">
      {/* Slim header */}
      <div className="agent-studio-header h-14 px-4 border-b border-line flex items-center justify-between gap-2 shrink-0 relative">
        <div className="flex items-center gap-2.5 min-w-0">
          <div className="w-7 h-7 rounded-lg bg-accent hover:bg-accent-hover flex items-center justify-center text-accent-fg shrink-0">
            <Sparkles className="w-3.5 h-3.5" />
          </div>
          <h4 className="text-sm font-semibold text-fg truncate">NeuronForce AI</h4>
          <span
            title={p.aiEnabled ? `Online · ${p.modelName}` : "No model API key configured"}
            className={`w-2 h-2 rounded-full shrink-0 ${p.aiEnabled ? "bg-ok" : "bg-crit"}`}
          />
          {!p.aiEnabled && <span className="text-[11px] text-crit">Model offline</span>}
        </div>

        <div className="flex items-center gap-0.5 shrink-0">
          {p.onOpenLog && (
            <IconButton onClick={p.onOpenLog} title="Run log">
              <ListChecks className="w-4 h-4" />
              <span className="hidden md:inline">Run log</span>
            </IconButton>
          )}
          <IconButton onClick={() => setShowHistory((v) => !v)} title="Conversation history">
            <History className="w-4 h-4" />
            <span className="hidden md:inline">History</span>
          </IconButton>
          <IconButton
            onClick={() => {
              setShowHistory(false);
              p.onNewChat();
            }}
            title="New conversation"
          >
            <SquarePen className="w-4 h-4" />
            <span className="hidden md:inline">New chat</span>
          </IconButton>
        </div>

        {showHistory && (
          <>
            <div className="fixed inset-0 z-10" onClick={() => setShowHistory(false)} />
            <div className="absolute right-3 top-full mt-1 w-80 max-h-96 overflow-y-auto z-20 rounded-xl border border-line bg-surface shadow-[var(--shadow-pop)]">
              {p.threads.length === 0 ? (
                <div className="p-4 text-xs text-fg-muted">No saved conversations yet.</div>
              ) : (
                p.threads.map((t) => (
                  <div
                    key={t.id}
                    className={`group flex items-center gap-2 px-3 py-2.5 border-b border-line last:border-0 cursor-pointer hover:bg-surface-2 ${
                      t.id === p.activeThreadId ? "bg-accent/10" : ""
                    }`}
                    onClick={() => {
                      setShowHistory(false);
                      p.onOpenThread(t.id);
                    }}
                  >
                    <div className="min-w-0 flex-1">
                      <div className="text-xs font-medium text-fg truncate">{t.title}</div>
                      {t.last_message_preview && <div className="text-[10px] text-fg-subtle truncate">{t.last_message_preview}</div>}
                    </div>
                    <button
                      onClick={(e) => {
                        e.stopPropagation();
                        p.onDeleteThread(t.id);
                      }}
                      className="p-1 rounded-md text-fg-subtle hover:text-crit hover:bg-crit/10 opacity-0 group-hover:opacity-100 cursor-pointer"
                      title="Delete conversation"
                    >
                      <Trash2 className="w-3.5 h-3.5" />
                    </button>
                  </div>
                ))
              )}
            </div>
          </>
        )}
      </div>

      {/* Conversation */}
      <div ref={scrollRef} className="agent-chat-timeline flex-1 min-h-0 overflow-y-auto">
        <div className="max-w-3xl mx-auto w-full px-4 md:px-6 py-6 space-y-6">
          {p.items.length === 0 ? (
            <div className="min-h-[50vh] flex flex-col items-center justify-center text-center gap-4">
              <div className="agent-empty-icon w-12 h-12 rounded-2xl bg-accent/10 border border-accent/30 flex items-center justify-center">
                <Sparkles className="w-6 h-6 text-info" />
              </div>
              <div>
                <h5 className="text-lg font-semibold text-fg">How can I help?</h5>
                <p className="text-sm text-fg-muted mt-1 max-w-md">
                  Ask about deals, contacts, tickets or your calendar, or give me a task. I&apos;ll ask when something is
                  missing and show every change before I make it.
                </p>
              </div>
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-2 w-full max-w-xl pt-2">
                {SUGGESTIONS.map((c) => (
                  <button
                    key={c.title}
                    onClick={() => p.onSend(c.prompt)}
                    className="agent-sample-btn px-3.5 py-3 rounded-xl bg-surface border border-line hover:border-accent/30 text-left transition-colors cursor-pointer group"
                  >
                    <div className="text-[13px] font-medium text-fg group-hover:text-accent">{c.title}</div>
                    <div className="text-[11px] text-fg-subtle mt-0.5">{c.hint}</div>
                  </button>
                ))}
              </div>
            </div>
          ) : (
            p.items.map((m) => {
              if (m.role === "user") {
                return (
                  <div key={m.id} className="flex justify-end">
                    <div className="max-w-[85%] px-4 py-2.5 rounded-2xl rounded-br-md text-sm leading-relaxed bg-accent text-accent-fg whitespace-pre-wrap">
                      {m.text}
                    </div>
                  </div>
                );
              }

              const isLast = m.id === lastAssistantId;
              const thinking = m.streaming && !m.text;
              const waiting = isLast && !!p.pending;
              // Records already shown on a confirmation card are not repeated as chips
              const shownOnCards = new Set(
                m.steps.filter((s) => s.approved).flatMap((s) => (s.entities || []).map((e) => `${e.type}:${e.id}`)),
              );
              const entities = m.steps
                .filter((s) => !s.approved)
                .flatMap((s) => s.entities || [])
                .filter((e) => !shownOnCards.has(`${e.type}:${e.id}`));

              return (
                <div key={m.id} className="flex items-start gap-3">
                  <div
                    className={`w-7 h-7 mt-0.5 rounded-lg flex items-center justify-center shrink-0 bg-accent hover:bg-accent-hover text-accent-fg ${
                      m.streaming ? "animate-pulse" : ""
                    }`}
                  >
                    <Sparkles className="w-3.5 h-3.5" />
                  </div>

                  <div className="flex flex-col gap-2.5 min-w-0 flex-1">
                    <AgentFlow
                      steps={m.steps}
                      telemetry={m.telemetry}
                      streaming={m.streaming}
                      failed={!!m.error}
                      waiting={waiting}
                    />

                    {thinking && !m.steps.some((s) => s.kind !== "llm") && (
                      <div className="flex items-center gap-1.5 py-1" aria-label="Thinking">
                        {[0, 150, 300].map((d) => (
                          <span key={d} className="w-1.5 h-1.5 rounded-full bg-fg-subtle animate-bounce" style={{ animationDelay: `${d}ms` }} />
                        ))}
                      </div>
                    )}

                    {m.text && (
                      <div className="agent-message-text text-sm leading-relaxed text-fg">
                        <MarkdownRenderer content={m.text} />
                        {m.streaming && <span className="inline-block w-1.5 h-4 ml-0.5 bg-info animate-pulse align-middle" />}
                      </div>
                    )}

                    <StepCards steps={m.steps} onFollowUp={isLast && !busy ? p.onSend : undefined} />

                    {m.resolved?.map((r, i) => (
                      <div key={i} className="text-xs text-fg-muted flex items-center gap-1.5">
                        <CheckCircle2 className="w-3.5 h-3.5 text-accent" />
                        {r.summary}
                      </div>
                    ))}

                    {!m.streaming && m.text && entities.length > 0 && <EntityChips entities={entities} max={4} />}

                    {m.error && (
                      <div className="rounded-xl border border-crit/30 bg-crit/10 p-3 flex items-start gap-2 text-xs text-crit">
                        <AlertTriangle className="w-4 h-4 text-crit shrink-0 mt-0.5" />
                        <div className="flex-1">
                          <div className="font-semibold">Something went wrong</div>
                          <div className="text-crit mt-0.5">{m.error.message}</div>
                        </div>
                        {m.error.retryable !== false && isLast && (
                          <button
                            onClick={p.onRetry}
                            className="px-2.5 py-1 rounded-lg bg-crit/10 hover:bg-crit/10 border border-crit/30 text-crit font-semibold flex items-center gap-1 cursor-pointer"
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

                    {!m.streaming && m.text && (
                      <div className="flex items-center gap-3 text-[11px]">
                        <CopyButton text={m.text} />
                      </div>
                    )}
                  </div>
                </div>
              );
            })
          )}
        </div>
      </div>

      {/* Composer */}
      <div className="agent-input-bar shrink-0 px-4 md:px-6 pb-4 pt-2">
        <form
          onSubmit={submit}
          className="agent-composer max-w-3xl mx-auto flex items-end gap-2 rounded-2xl border border-line bg-surface px-3 py-2 focus-within:border-accent/30 transition-colors"
        >
          <textarea
            ref={inputRef}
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
                ? "Review the change above, or ask something else…"
                : p.status === "awaiting_input"
                  ? "Pick an option above, or type a new request…"
                  : "Ask about your CRM or give me a task…"
            }
            rows={1}
            className="agent-input-textarea flex-1 bg-transparent py-1.5 text-sm text-fg placeholder:text-fg-subtle focus:outline-none resize-none"
          />
          {busy ? (
            <button
              type="button"
              onClick={p.onStop}
              title="Stop"
              className="w-8 h-8 rounded-lg bg-surface-2 hover:bg-line-strong text-fg flex items-center justify-center cursor-pointer shrink-0"
            >
              <Square className="w-3.5 h-3.5 fill-current" />
            </button>
          ) : (
            <button
              type="submit"
              disabled={!input.trim()}
              title="Send"
              className="w-8 h-8 rounded-lg bg-accent hover:bg-accent-hover text-accent-fg flex items-center justify-center cursor-pointer disabled:opacity-30 disabled:cursor-not-allowed shrink-0 transition-colors"
            >
              <ArrowUp className="w-4 h-4" />
            </button>
          )}
        </form>
        <div className="max-w-3xl mx-auto mt-1.5 text-center text-[10px] text-fg-subtle">
          Every change is shown for your approval before it happens.
        </div>
      </div>
    </div>
  );
}
