"use client";

import { useCallback, useEffect, useReducer, useRef } from "react";
import { api } from "../lib/api";
import { streamAgent } from "../lib/agentStream";
import {
  AgentStatus,
  AgentStep,
  AgentTelemetry,
  ApprovalDecision,
  ChatItem,
  PendingRequest,
} from "../types/agent";

const STORAGE_KEY = "neuronforce_agent_thread";

interface State {
  threadId: string | null;
  items: ChatItem[];
  status: AgentStatus;
  pending: PendingRequest | null;
}

type Action =
  | { type: "reset" }
  | { type: "loaded"; threadId: string; items: ChatItem[]; pending: PendingRequest | null }
  | { type: "thread"; id: string }
  | { type: "user"; user: ChatItem; assistant: ChatItem }
  | { type: "resume_start" }
  | { type: "resolved"; kind: "input" | "approval"; summary: string }
  | { type: "event"; name: string; data: any }
  | { type: "aborted" }
  | { type: "failed"; message: string }
  | { type: "ended" };

const initial: State = { threadId: null, items: [], status: "idle", pending: null };

function patchLast(items: ChatItem[], fn: (it: ChatItem) => ChatItem): ChatItem[] {
  for (let i = items.length - 1; i >= 0; i--) {
    if (items[i].role === "assistant") {
      const copy = items.slice();
      copy[i] = fn(items[i]);
      return copy;
    }
  }
  return items;
}

function upsertStep(steps: AgentStep[], step: AgentStep): AgentStep[] {
  const idx = steps.findIndex((s) => s.id === step.id);
  if (idx === -1) return [...steps, step];
  const copy = steps.slice();
  copy[idx] = { ...steps[idx], ...step };
  return copy;
}

function reducer(state: State, action: Action): State {
  switch (action.type) {
    case "reset":
      return initial;
    case "loaded":
      return {
        threadId: action.threadId,
        items: action.items,
        pending: action.pending,
        status:
          action.pending?.type === "approval_required"
            ? "awaiting_approval"
            : action.pending
              ? "awaiting_input"
              : "idle",
      };
    case "thread":
      return { ...state, threadId: action.id };
    case "user":
      return {
        ...state,
        status: "streaming",
        pending: null,
        items: [...state.items, action.user, action.assistant],
      };
    case "resume_start":
      return {
        ...state,
        status: "streaming",
        pending: null,
        items: patchLast(state.items, (it) => ({ ...it, streaming: true, error: undefined })),
      };
    case "resolved":
      return {
        ...state,
        items: patchLast(state.items, (it) => ({
          ...it,
          resolved: [...(it.resolved || []), { kind: action.kind, summary: action.summary }],
        })),
      };
    case "event": {
      const { name, data } = action;
      switch (name) {
        case "step":
          return {
            ...state,
            items: patchLast(state.items, (it) => ({ ...it, steps: upsertStep(it.steps, data as AgentStep) })),
          };
        case "token":
          return {
            ...state,
            items: patchLast(state.items, (it) => ({ ...it, text: it.text + (data.text || "") })),
          };
        case "telemetry":
          return {
            ...state,
            items: patchLast(state.items, (it) => ({ ...it, telemetry: data as AgentTelemetry })),
          };
        case "input_required":
          return {
            ...state,
            status: "awaiting_input",
            pending: data as PendingRequest,
            items: patchLast(state.items, (it) => ({ ...it, streaming: false })),
          };
        case "approval_required":
          return {
            ...state,
            status: "awaiting_approval",
            pending: data as PendingRequest,
            items: patchLast(state.items, (it) => ({ ...it, streaming: false })),
          };
        case "message_done":
          return {
            ...state,
            status: "idle",
            pending: null,
            items: patchLast(state.items, (it) => ({
              ...it,
              text: data.text || it.text,
              streaming: false,
            })),
          };
        case "error":
          return {
            ...state,
            status: "error",
            pending: null,
            items: patchLast(state.items, (it) => ({
              ...it,
              streaming: false,
              error: { message: data.message, code: data.code, retryable: data.retryable ?? true },
            })),
          };
        case "thread":
          return { ...state, threadId: data.id };
        default:
          return state;
      }
    }
    case "aborted":
      return {
        ...state,
        status: "idle",
        items: patchLast(state.items, (it) => ({
          ...it,
          streaming: false,
          text: it.text || "Stopped.",
        })),
      };
    case "failed":
      return {
        ...state,
        status: "error",
        items: patchLast(state.items, (it) => ({
          ...it,
          streaming: false,
          error: { message: action.message, retryable: true },
        })),
      };
    case "ended":
      return state.status === "streaming"
        ? { ...state, status: "idle", items: patchLast(state.items, (it) => ({ ...it, streaming: false })) }
        : state;
    default:
      return state;
  }
}

function summarizeAnswers(pending: PendingRequest | null, answers: Record<string, any>): string {
  if (!pending || pending.type !== "input_required") return "Answered";
  return pending.request.fields
    .map((f) => {
      const v = answers[f.key];
      if (v === undefined || v === null || v === "") return null;
      const opt = f.options.find((o) => String(o.value) === String(v));
      return `${f.label}: ${opt ? opt.label : v}`;
    })
    .filter(Boolean)
    .join(" · ");
}

export function useAgentThread(onActivity?: () => void) {
  const [state, dispatch] = useReducer(reducer, initial);
  const abortRef = useRef<AbortController | null>(null);
  const stateRef = useRef(state);
  useEffect(() => {
    stateRef.current = state; // callbacks read the latest state without re-subscribing
  });
  const lastUserText = useRef<string>("");

  const run = useCallback(
    async (path: string, body: unknown) => {
      abortRef.current?.abort();
      const ctrl = new AbortController();
      abortRef.current = ctrl;
      try {
        await streamAgent(
          path,
          body,
          (name, data) => {
            dispatch({ type: "event", name, data });
            if (name === "thread" || name === "message_done") onActivity?.();
          },
          ctrl.signal,
        );
        dispatch({ type: "ended" });
      } catch (e) {
        if (ctrl.signal.aborted) dispatch({ type: "aborted" });
        else dispatch({ type: "failed", message: e instanceof Error ? e.message : "Request failed" });
      } finally {
        onActivity?.();
      }
    },
    [onActivity],
  );

  const ensureThread = useCallback(async (): Promise<string> => {
    if (stateRef.current.threadId) return stateRef.current.threadId;
    const t = await api.createAgentThread();
    dispatch({ type: "thread", id: t.id });
    localStorage.setItem(STORAGE_KEY, t.id);
    return t.id;
  }, []);

  const send = useCallback(
    async (text: string) => {
      const msg = text.trim();
      if (!msg || stateRef.current.status === "streaming") return;
      lastUserText.current = msg;
      const turn = stateRef.current.items.filter((i) => i.role === "user").length + 1;
      const now = Date.now();
      dispatch({
        type: "user",
        user: { id: `u-${now}`, role: "user", text: msg, turn, steps: [] },
        assistant: { id: `a-${now}`, role: "assistant", text: "", turn, steps: [], streaming: true },
      });
      try {
        const id = await ensureThread();
        await run(`/ai-agents/threads/${id}/messages`, { message: msg });
      } catch (e) {
        dispatch({ type: "failed", message: e instanceof Error ? e.message : "Could not start the conversation" });
      }
    },
    [ensureThread, run],
  );

  const resume = useCallback(
    async (body: Record<string, unknown>, summary: { kind: "input" | "approval"; text: string }) => {
      const id = stateRef.current.threadId;
      if (!id) return;
      dispatch({ type: "resolved", kind: summary.kind, summary: summary.text });
      dispatch({ type: "resume_start" });
      await run(`/ai-agents/threads/${id}/resume`, body);
    },
    [run],
  );

  const answer = useCallback(
    (answers: Record<string, any>) =>
      resume({ answers }, { kind: "input", text: summarizeAnswers(stateRef.current.pending, answers) }),
    [resume],
  );

  const decide = useCallback(
    (decisions: ApprovalDecision[]) => {
      const p = stateRef.current.pending;
      const titles =
        p && p.type === "approval_required"
          ? p.actions.map((a) => {
              const d = decisions.find((x) => x.id === a.id);
              return `${d?.approve ? "Approved" : "Declined"}: ${a.title}`;
            })
          : [];
      return resume({ decisions }, { kind: "approval", text: titles.join(" · ") || "Decision sent" });
    },
    [resume],
  );

  const cancelPending = useCallback(
    () => resume({ cancel: true }, { kind: "input", text: "Cancelled" }),
    [resume],
  );

  const stop = useCallback(() => abortRef.current?.abort(), []);

  const retry = useCallback(() => {
    const text = lastUserText.current;
    if (text) send(text);
  }, [send]);

  const newChat = useCallback(() => {
    abortRef.current?.abort();
    localStorage.removeItem(STORAGE_KEY);
    dispatch({ type: "reset" });
  }, []);

  const open = useCallback(async (id: string) => {
    abortRef.current?.abort();
    try {
      const t = await api.getAgentThread(id);
      const items: ChatItem[] = t.messages.map((m) => ({
        id: m.id || `${m.role}-${m.turn}`,
        role: m.role,
        text: m.text,
        turn: m.turn,
        steps: m.steps || [],
      }));
      // A question/approval still waiting belongs to the last assistant turn
      if (t.pending) {
        const lastUser = items.filter((i) => i.role === "user").length;
        if (!items.length || items[items.length - 1].role === "user") {
          items.push({ id: `a-pending-${id}`, role: "assistant", text: "", turn: lastUser, steps: [] });
        }
      }
      dispatch({ type: "loaded", threadId: id, items, pending: t.pending });
      localStorage.setItem(STORAGE_KEY, id);
    } catch {
      localStorage.removeItem(STORAGE_KEY);
      dispatch({ type: "reset" });
    }
  }, []);

  // Restore the last conversation after a reload
  useEffect(() => {
    const saved = typeof window !== "undefined" ? localStorage.getItem(STORAGE_KEY) : null;
    if (saved) open(saved);
  }, [open]);

  useEffect(() => () => abortRef.current?.abort(), []);

  return { ...state, send, answer, decide, cancelPending, stop, retry, newChat, open };
}
