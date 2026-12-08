/** Types for the conversational AI agent (SSE protocol of /api/ai-agents/threads/*). */

export type AgentRisk = "read" | "write" | "external";

export interface AgentEntity {
  type: string;
  id: number;
  label: string;
  href?: string;
}

export interface AgentStep {
  id: string;
  kind: "llm" | "tool" | "input" | "approval";
  name: string;
  status: "running" | "done" | "error" | "declined";
  summary?: string;
  latency_ms?: number;
  args?: Record<string, unknown>;
  risk?: AgentRisk;
  entities?: AgentEntity[];
  result?: Record<string, any> | null;
  tokens_in?: number;
  tokens_out?: number;
  approved?: boolean;
  turn?: number;
}

export interface InputOption {
  value: string | number;
  label: string;
  description?: string;
}

export type InputKind =
  | "choice"
  | "multi_choice"
  | "entity"
  | "date"
  | "datetime"
  | "number"
  | "text";

export interface InputField {
  key: string;
  label: string;
  kind: InputKind;
  options: InputOption[];
  suggested?: string | number | null;
  required?: boolean;
  placeholder?: string;
}

export interface InputRequest {
  question: string;
  fields: InputField[];
  allow_free_text: boolean;
  tool?: string | null;
}

export interface ApprovalField {
  key: string;
  label: string;
  value: any;
  type: "text" | "textarea" | "number" | "datetime" | "boolean";
  editable: boolean;
}

export interface ApprovalDiff {
  key: string;
  label: string;
  from: any;
  to: any;
  type: string;
}

export interface ApprovalAction {
  id: string;
  tool: string;
  risk: AgentRisk;
  title: string;
  kind: "create" | "update" | "delete" | "email";
  args: Record<string, any>;
  target: { type: string; id: number | null; label: string } | null;
  fields: ApprovalField[];
  diff: ApprovalDiff[];
  warning?: string;
}

export type PendingRequest =
  | { type: "input_required"; call_id: string; request: InputRequest }
  | { type: "approval_required"; actions: ApprovalAction[] };

export interface ApprovalDecision {
  id: string;
  approve: boolean;
  args?: Record<string, any>;
}

export interface AgentTelemetry {
  model: string;
  input_tokens: number;
  output_tokens: number;
  llm_calls: number;
  cost_usd: number;
  cost_estimated: boolean;
  tool_calls: number;
  latency_ms: number;
}

export interface ChatItem {
  id: string;
  role: "user" | "assistant";
  text: string;
  turn: number;
  steps: AgentStep[];
  telemetry?: AgentTelemetry;
  error?: { message: string; code?: string; retryable?: boolean };
  streaming?: boolean;
  /** Answered questions / decisions, shown collapsed under the message. */
  resolved?: { kind: "input" | "approval"; summary: string }[];
}

export interface ThreadSummary {
  id: string;
  title: string;
  last_message_preview?: string | null;
  turn_count: number;
  created_at?: string;
  updated_at?: string;
}

export interface ThreadDetail extends ThreadSummary {
  messages: {
    id: string;
    role: "user" | "assistant";
    text: string;
    turn: number;
    steps?: AgentStep[];
  }[];
  pending: PendingRequest | null;
}

export interface AgentCapabilities {
  domains: {
    domain: string;
    tools: { name: string; risk: AgentRisk; summary: string }[];
  }[];
  tool_count: number;
  model: string;
  ai_enabled: boolean;
}

export type AgentStatus =
  | "idle"
  | "streaming"
  | "awaiting_input"
  | "awaiting_approval"
  | "error";
