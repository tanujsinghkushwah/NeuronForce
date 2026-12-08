"use client";

import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import Header from "../../components/Header";
import { api } from "../../lib/api";
import { AIAgentStats, AIAgentTask } from "../../types/crm";
import { AgentCapabilities, ThreadSummary } from "../../types/agent";
import { useAgentThread } from "../../hooks/useAgentThread";
import AgentChatStudio from "../../components/ai-agents/AgentChatStudio";
import AgentTimeline from "../../components/ai-agents/AgentTimeline";
import AgentCardFleet from "../../components/ai-agents/AgentCardFleet";
import { RotateCw, Terminal } from "lucide-react";

export default function AIAgentsPage() {
  const [stats, setStats] = useState<AIAgentStats | null>(null);
  const [tasks, setTasks] = useState<AIAgentTask[]>([]);
  const [statsError, setStatsError] = useState<string | null>(null);
  const [capabilities, setCapabilities] = useState<AgentCapabilities | null>(null);
  const [threads, setThreads] = useState<ThreadSummary[]>([]);
  const [selectedTurn, setSelectedTurn] = useState<number | null>(null);
  const [prefilledInput, setPrefilledInput] = useState<string>("");
  const [viewingTask, setViewingTask] = useState<AIAgentTask | null>(null);

  const studioRef = useRef<HTMLDivElement>(null);

  const loadData = useCallback(async () => {
    try {
      const [statsData, tasksData] = await Promise.all([
        api.getAIStats(),
        api.getAITasks({ limit: 15 }),
      ]);
      setStats(statsData);
      setTasks(tasksData);
      setStatsError(null);
    } catch (e) {
      // Real numbers only: show that telemetry is unavailable instead of inventing stats
      setStatsError(e instanceof Error ? e.message : "Telemetry unavailable");
    }
  }, []);

  const loadThreads = useCallback(async () => {
    try {
      setThreads(await api.listAgentThreads());
    } catch {
      /* history is optional */
    }
  }, []);

  const onActivity = useCallback(() => {
    loadThreads();
    loadData();
  }, [loadThreads, loadData]);

  const agent = useAgentThread(onActivity);

  useEffect(() => {
    loadData();
    loadThreads();
    api.getAgentCapabilities().then(setCapabilities).catch(() => {});
    if (typeof window !== "undefined") {
      window.scrollTo({ top: 0, left: 0, behavior: "instant" });
    }
  }, [loadData, loadThreads]);

  // The timeline follows the newest turn unless the user picked an older one
  const latestTurn = useMemo(
    () => agent.items.filter((i) => i.role === "assistant").slice(-1)[0]?.turn ?? null,
    [agent.items],
  );
  useEffect(() => {
    setSelectedTurn(null);
  }, [agent.threadId, latestTurn]);
  const activeTurn = selectedTurn ?? latestTurn;
  const activeItem = agent.items.find((i) => i.role === "assistant" && i.turn === activeTurn);

  const handleSelectAgentPrompt = (prompt: string) => {
    setPrefilledInput(prompt);
    studioRef.current?.scrollIntoView({ behavior: "smooth" });
  };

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
    <div className="flex-1 flex flex-col pb-16">
      <Header
        title="AI Agent Orchestration &amp; Observability"
        subtitle="Ask anything about your CRM, or give a task. Every step is visible and every change needs your approval"
      />

      <div className="p-6 md:p-8 space-y-6 max-w-7xl mx-auto w-full">
        {/* ─── Split-View Studio: Conversational Chat + LangGraph Visualizer ─── */}
        <div ref={studioRef} id="agent-studio" className="space-y-3">
          <div className="flex items-center justify-between flex-wrap gap-2">
            <div>
              <div className="flex items-center gap-2 flex-wrap">
                <span className="agent-model-badge px-2.5 py-1 rounded-full text-[11px] font-bold bg-indigo-500/20 text-indigo-300 border border-indigo-500/30 flex items-center gap-1.5 font-mono">
                  <Terminal className="w-3.5 h-3.5 text-cyan-400" />
                  Model: {capabilities?.model || stats?.ai_model || "…"}
                </span>
                <span className="text-xs text-emerald-400 font-semibold flex items-center gap-1.5">
                  <span className="w-2 h-2 rounded-full bg-emerald-400 animate-pulse" />
                  OpenRouter · tool-calling agent
                </span>
              </div>
              <h3 className="text-xl font-bold text-white mt-1.5">
                AI Assistant Studio
              </h3>
            </div>

            <div className="text-xs text-slate-400 font-medium hidden md:block">
              Streaming · approvals before every change · real telemetry
            </div>
          </div>

          {/* Split View Container (Expanded for greater visibility) */}
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 h-[760px] lg:h-[calc(100vh-210px)] min-h-[700px] max-h-[860px]">
            {/* Left Pane (7 Cols): Conversational Chat Studio */}
            <div className="lg:col-span-7 h-full min-h-0 flex flex-col overflow-hidden">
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
                selectedTurn={activeTurn}
                onSelectTurn={setSelectedTurn}
                threads={threads}
                activeThreadId={agent.threadId}
                onOpenThread={agent.open}
                onDeleteThread={handleDeleteThread}
                modelName={capabilities?.model || stats?.ai_model || "…"}
                aiEnabled={capabilities?.ai_enabled ?? true}
                initialInput={prefilledInput}
              />
            </div>

            {/* Right Pane (5 Cols): live execution timeline */}
            <div className="lg:col-span-5 h-full min-h-0 flex flex-col overflow-hidden">
              <AgentTimeline
                steps={activeItem?.steps ?? []}
                telemetry={activeItem?.telemetry}
                status={agent.status}
                capabilities={capabilities}
                turnLabel={activeTurn ? `Turn ${activeTurn}` : undefined}
              />
            </div>
          </div>
        </div>

        {/* ─── Autonomous Agent Fleet (5 Active + 3 Coming Soon) ──────────── */}
        <AgentCardFleet onSelectAgentPrompt={handleSelectAgentPrompt} />

        {statsError && (
          <div className="rounded-xl border border-amber-500/30 bg-amber-500/10 p-3 text-xs text-amber-200">
            Telemetry is unavailable right now ({statsError}). Chat is unaffected.
          </div>
        )}

        {/* ─── Audit Trail: Task Execution History ───────────────────────── */}
        <div className="glass-panel p-6 rounded-2xl border border-white/10">
          <div className="flex items-center justify-between mb-4">
            <div>
              <h3 className="text-base font-bold text-white tracking-tight">
                Task Execution Log
              </h3>
              <p className="text-xs text-slate-400">
                Complete trace record with real token costs, latency,
                and trigger sources
              </p>
            </div>
            <button
              onClick={loadData}
              className="text-xs text-indigo-400 hover:text-indigo-300 flex items-center gap-1 cursor-pointer"
            >
              <RotateCw className="w-3.5 h-3.5" />
              <span>Refresh Log</span>
            </button>
          </div>

          <div className="overflow-x-auto">
            <table className="w-full text-left border-collapse text-xs">
              <thead>
                <tr className="agent-table-head border-b border-white/10 bg-slate-900/60 text-slate-400 uppercase tracking-wider font-semibold">
                  <th className="py-3.5 pl-4">Task Type</th>
                  <th className="py-3.5">Triggered By</th>
                  <th className="py-3.5">Status</th>
                  <th className="py-3.5">Confidence</th>
                  <th className="py-3.5">Actual Cost</th>
                  <th className="py-3.5">Latency</th>
                  <th className="py-3.5 pr-4 text-right">Details</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-white/5">
                {tasks.map((task) => (
                  <tr
                    key={task.id}
                    onClick={() => setViewingTask(task)}
                    className="hover:bg-white/[0.02] transition-colors cursor-pointer group"
                  >
                    <td className="py-3.5 pl-4 font-semibold text-white group-hover:text-indigo-300 font-mono">
                      {task.task_type.replace("_", " ").toUpperCase()}
                    </td>
                    <td className="py-3.5 text-slate-400">
                      <span className="agent-trigger-badge px-2 py-0.5 rounded-md bg-slate-800 text-[10px] text-slate-300 font-mono">
                        {task.triggered_by}
                      </span>
                    </td>
                    <td className="py-3.5">
                      <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-emerald-500/15 text-emerald-400 border border-emerald-500/30 uppercase">
                        {task.status}
                      </span>
                    </td>
                    <td className="py-3.5 font-bold text-cyan-400">
                      {task.confidence_score
                        ? `${Math.round(task.confidence_score * 100)}%`
                        : "—"}
                    </td>
                    <td className="py-3.5 font-mono text-emerald-400">
                      {task.actual_cost != null ? `$${task.actual_cost.toFixed(4)}` : "—"}
                    </td>
                    <td className="py-3.5 text-slate-400 font-mono">
                      {task.latency_ms != null ? `${task.latency_ms}ms` : "—"}
                    </td>
                    <td className="py-3.5 pr-4 text-right">
                      <span className="text-indigo-400 group-hover:underline text-[11px]">
                        Inspect &rarr;
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </div>
      </div>

      {/* Task JSON Modal */}
      {viewingTask && (
        <div className="fixed inset-0 z-50 bg-black/70 backdrop-blur-sm flex items-center justify-center p-4">
          <div className="glass-dropdown w-full max-w-xl p-6 rounded-2xl border border-white/20 animate-in fade-in zoom-in-95 duration-200">
            <div className="flex items-center justify-between pb-3 border-b border-white/10 mb-4">
              <h3 className="text-base font-bold text-white">
                Task Execution Details #{viewingTask.id}
              </h3>
              <button
                onClick={() => setViewingTask(null)}
                className="text-slate-400 hover:text-white cursor-pointer"
              >
                ✕
              </button>
            </div>

            <div className="space-y-4 text-xs font-mono">
              <div className="grid grid-cols-3 gap-2 p-3 rounded-xl bg-slate-900 border border-white/10">
                <div>
                  <span className="text-slate-400 block text-[10px]">Cost</span>
                  <span className="text-emerald-400 font-bold">
                    {viewingTask.actual_cost != null ? `$${viewingTask.actual_cost.toFixed(4)}` : "—"}
                  </span>
                </div>
                <div>
                  <span className="text-slate-400 block text-[10px]">
                    Latency
                  </span>
                  <span className="text-white font-bold">
                    {viewingTask.latency_ms != null ? `${viewingTask.latency_ms}ms` : "—"}
                  </span>
                </div>
                <div>
                  <span className="text-slate-400 block text-[10px]">
                    Confidence
                  </span>
                  <span className="text-cyan-400 font-bold">
                    {viewingTask.confidence_score != null ? `${Math.round(viewingTask.confidence_score * 100)}%` : "—"}
                  </span>
                </div>
              </div>

              <div>
                <span className="text-slate-400 text-[11px] block mb-1">
                  Output Payload
                </span>
                <pre className="p-3 rounded-xl bg-black border border-white/10 text-cyan-300 overflow-x-auto max-h-64">
                  {JSON.stringify(viewingTask.output_data, null, 2)}
                </pre>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
