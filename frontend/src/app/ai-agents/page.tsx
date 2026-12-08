"use client";

import React, { useCallback, useEffect, useState } from "react";
import Header from "../../components/Header";
import { api } from "../../lib/api";
import { AIAgentTask } from "../../types/crm";
import { AgentCapabilities, ThreadSummary } from "../../types/agent";
import { useAgentThread } from "../../hooks/useAgentThread";
import AgentChatStudio from "../../components/ai-agents/AgentChatStudio";
import { RotateCw, X } from "lucide-react";

const fmtTask = (t: string) => t.replace(/_/g, " ").replace(/^\w/, (c) => c.toUpperCase());

/** Slide-over with the persisted run history (AIAgentTask rows): out of the way until asked for. */
function RunLog({ onClose }: { onClose: () => void }) {
  const [tasks, setTasks] = useState<AIAgentTask[] | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [open, setOpen] = useState<AIAgentTask | null>(null);

  const load = useCallback(async () => {
    try {
      setTasks(await api.getAITasks({ limit: 30 }));
      setError(null);
    } catch (e) {
      setError(e instanceof Error ? e.message : "Run log unavailable");
    }
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  return (
    <div className="fixed inset-0 z-50 flex justify-end">
      <div className="absolute inset-0 bg-surface-2 backdrop-blur-[2px]" onClick={onClose} />
      <aside className="agent-studio-pane relative w-full max-w-md h-full bg-surface border-l border-line flex flex-col shadow-[var(--shadow-pop)]">
        <div className="agent-studio-header h-14 px-4 border-b border-line flex items-center gap-2 shrink-0">
          <h4 className="text-sm font-semibold text-fg">Run log</h4>
          <span className="text-[11px] text-fg-subtle">Recent agent runs</span>
          <button onClick={load} title="Refresh" className="ml-auto p-1.5 rounded-lg text-fg-muted hover:text-fg hover:bg-surface-2 cursor-pointer">
            <RotateCw className="w-4 h-4" />
          </button>
          <button onClick={onClose} title="Close" className="p-1.5 rounded-lg text-fg-muted hover:text-fg hover:bg-surface-2 cursor-pointer">
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto">
          {error && <div className="m-4 rounded-xl border border-warn/30 bg-warn/10 p-3 text-xs text-warn">{error}</div>}
          {tasks && tasks.length === 0 && <div className="p-6 text-center text-xs text-fg-subtle">No runs yet.</div>}
          {tasks?.map((t) => (
            <div key={t.id} className="border-b border-line">
              <button
                onClick={() => setOpen(open?.id === t.id ? null : t)}
                className="w-full px-4 py-3 text-left hover:bg-surface-2 cursor-pointer flex items-center gap-3"
              >
                <span className={`w-1.5 h-1.5 rounded-full shrink-0 ${t.status === "completed" ? "bg-ok" : t.status === "failed" ? "bg-crit" : "bg-warn"}`} />
                <div className="min-w-0 flex-1">
                  <div className="text-xs font-medium text-fg truncate">{fmtTask(t.task_type)}</div>
                  <div className="text-[10px] text-fg-subtle truncate">{t.triggered_by}</div>
                </div>
                <div className="text-right text-[10px] font-mono text-fg-muted shrink-0">
                  {t.latency_ms != null && <div>{(t.latency_ms / 1000).toFixed(1)}s</div>}
                  {t.actual_cost != null && <div className="text-fg-subtle">${t.actual_cost.toFixed(4)}</div>}
                </div>
              </button>
              {open?.id === t.id && (
                <pre className="mx-4 mb-3 p-3 rounded-xl bg-surface-2 border border-line text-[10px] text-info overflow-x-auto max-h-64">
                  {JSON.stringify(t.output_data, null, 2)}
                </pre>
              )}
            </div>
          ))}
        </div>
      </aside>
    </div>
  );
}

export default function AIAgentsPage() {
  const [capabilities, setCapabilities] = useState<AgentCapabilities | null>(null);
  const [threads, setThreads] = useState<ThreadSummary[]>([]);
  const [showLog, setShowLog] = useState(false);

  const loadThreads = useCallback(async () => {
    try {
      setThreads(await api.listAgentThreads());
    } catch {
      /* history is optional */
    }
  }, []);

  const agent = useAgentThread(loadThreads);

  useEffect(() => {
    loadThreads();
    api.getAgentCapabilities().then(setCapabilities).catch(() => {});
  }, [loadThreads]);

  const handleDeleteThread = async (id: string) => {
    try {
      await api.deleteAgentThread(id);
    } catch {
      /* ignore */
    }
    if (id === agent.threadId) agent.newChat();
    loadThreads();
  };

  return (
    <div className="h-screen flex flex-col min-h-0">
      <Header title="AI Assistant" subtitle="Ask about your CRM or hand off a task" />

      <div className="flex-1 min-h-0 p-3 md:p-4">
        <AgentChatStudio
          items={agent.items}
          status={agent.status}
          pending={agent.pending}
          onSend={agent.send}
          onAnswer={agent.answer}
          onDecide={agent.decide}
          onCancelPending={agent.cancelPending}
          onStop={agent.stop}
          onRetry={agent.retry}
          onNewChat={agent.newChat}
          threads={threads}
          activeThreadId={agent.threadId}
          onOpenThread={agent.open}
          onDeleteThread={handleDeleteThread}
          onOpenLog={() => setShowLog(true)}
          modelName={capabilities?.model || "…"}
          aiEnabled={capabilities?.ai_enabled ?? true}
        />
      </div>

      {showLog && <RunLog onClose={() => setShowLog(false)} />}
    </div>
  );
}
