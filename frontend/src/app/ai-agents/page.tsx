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
      <div className="absolute inset-0 bg-black/50 backdrop-blur-[2px]" onClick={onClose} />
      <aside className="agent-studio-pane relative w-full max-w-md h-full bg-[#080d1a] border-l border-white/10 flex flex-col shadow-2xl">
        <div className="agent-studio-header h-14 px-4 border-b border-white/[0.07] flex items-center gap-2 shrink-0">
          <h4 className="text-sm font-semibold text-white">Run log</h4>
          <span className="text-[11px] text-slate-500">Recent agent runs</span>
          <button onClick={load} title="Refresh" className="ml-auto p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-white/10 cursor-pointer">
            <RotateCw className="w-4 h-4" />
          </button>
          <button onClick={onClose} title="Close" className="p-1.5 rounded-lg text-slate-400 hover:text-white hover:bg-white/10 cursor-pointer">
            <X className="w-4 h-4" />
          </button>
        </div>

        <div className="flex-1 overflow-y-auto">
          {error && <div className="m-4 rounded-xl border border-amber-500/30 bg-amber-500/10 p-3 text-xs text-amber-200">{error}</div>}
          {tasks && tasks.length === 0 && <div className="p-6 text-center text-xs text-slate-500">No runs yet.</div>}
          {tasks?.map((t) => (
            <div key={t.id} className="border-b border-white/5">
              <button
                onClick={() => setOpen(open?.id === t.id ? null : t)}
                className="w-full px-4 py-3 text-left hover:bg-white/[0.03] cursor-pointer flex items-center gap-3"
              >
                <span className={`w-1.5 h-1.5 rounded-full shrink-0 ${t.status === "completed" ? "bg-emerald-400" : t.status === "failed" ? "bg-rose-400" : "bg-amber-400"}`} />
                <div className="min-w-0 flex-1">
                  <div className="text-xs font-medium text-slate-100 truncate">{fmtTask(t.task_type)}</div>
                  <div className="text-[10px] text-slate-500 truncate">{t.triggered_by}</div>
                </div>
                <div className="text-right text-[10px] font-mono text-slate-400 shrink-0">
                  {t.latency_ms != null && <div>{(t.latency_ms / 1000).toFixed(1)}s</div>}
                  {t.actual_cost != null && <div className="text-slate-500">${t.actual_cost.toFixed(4)}</div>}
                </div>
              </button>
              {open?.id === t.id && (
                <pre className="mx-4 mb-3 p-3 rounded-xl bg-black/60 border border-white/10 text-[10px] text-cyan-200 overflow-x-auto max-h-64">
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
