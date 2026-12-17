export interface User {
  id: string;
  email: string;
  full_name: string;
  plan: "free" | "pro" | "business";
  is_verified: boolean;
  created_at: string;
}

export interface TokenPair {
  access_token: string;
  refresh_token: string;
  token_type: string;
  expires_in: number;
  user: User;
}

export interface ApiErrorBody {
  error: {
    code: string;
    message: string;
    details?: unknown;
    request_id?: string | null;
  };
}

export interface MessageResponse {
  message: string;
}

export type MessageRole = "user" | "assistant" | "system";

export interface ChatMessageOut {
  id: string;
  role: MessageRole;
  content: string;
  sequence: number;
  model: string | null;
  finish_reason: string | null;
  token_count: number;
  created_at: string;
}

export interface Conversation {
  id: string;
  title: string;
  model: string;
  project_id: string | null;
  archived: boolean;
  created_at: string;
  updated_at: string;
  last_message_at: string | null;
}

export interface ConversationDetail extends Conversation {
  messages: ChatMessageOut[];
}

export type AssistTask =
  | "chat"
  | "explain"
  | "generate"
  | "debug"
  | "refactor"
  | "document"
  | "tests"
  | "review";

export interface UsageSummary {
  total_tokens: number;
  prompt_tokens: number;
  completion_tokens: number;
  requests: number;
}

export type ProjectStatus = "planning" | "active" | "archived";
export type TaskStatus = "todo" | "in_progress" | "done";
export type TaskPriority = "low" | "medium" | "high";

export interface Project {
  id: string;
  name: string;
  description: string;
  language: string;
  status: ProjectStatus;
  repository_url: string | null;
  created_at: string;
  updated_at: string;
  file_count: number;
  task_count: number;
}

export interface ProjectFile {
  id: string;
  filename: string;
  relative_path: string;
  content_type: string;
  size_bytes: number;
  sha256: string;
  truncated: boolean;
  created_at: string;
}

export interface ProjectFileDetail extends ProjectFile {
  content: string;
}

export interface ProjectTask {
  id: string;
  project_id: string;
  title: string;
  description: string;
  status: TaskStatus;
  priority: TaskPriority;
  position: number;
  created_at: string;
  updated_at: string;
}

export interface ContextPreview {
  query: string;
  files: { path: string; language: string; content: string }[];
  total_chars: number;
}

/* --- Billing ------------------------------------------------------------ */

export type PlanTier = "free" | "pro" | "business";

export interface Plan {
  tier: PlanTier;
  name: string;
  description: string;
  price_cents: number;
  currency: string;
  interval: "month" | "year";
  monthly_tokens: number;
  monthly_requests: number;
  monthly_executions: number;
  max_projects: number;
  max_context_files: number;
  features: string[];
}

export interface Subscription {
  plan: PlanTier;
  status: "active" | "trialing" | "past_due" | "canceled" | "incomplete";
  provider: string;
  current_period_start: string | null;
  current_period_end: string | null;
  cancel_at_period_end: boolean;
  canceled_at: string | null;
}

export interface UsageLimits {
  tokens_used: number;
  tokens_limit: number;
  tokens_remaining: number;
  requests_used: number;
  requests_limit: number;
  requests_remaining: number;
  executions_used: number;
  executions_limit: number;
  executions_remaining: number;
  period_start: string;
  quota_exhausted: boolean;
}

export interface Entitlements {
  plan: Plan;
  subscription: Subscription;
  usage: UsageLimits;
}

export interface Invoice {
  id: string;
  provider: string;
  amount_cents: number;
  currency: string;
  status: string;
  plan: PlanTier | null;
  hosted_invoice_url: string | null;
  paid_at: string | null;
  created_at: string;
}

/* --- Sandbox ------------------------------------------------------------ */

export type ExecutionStatus = "queued" | "running" | "passed" | "failed" | "timeout" | "error";

export interface ExecutionRun {
  id: string;
  language: string;
  status: ExecutionStatus;
  exit_code: number | null;
  stdout: string;
  stderr: string;
  duration_ms: number;
  output_truncated: boolean;
  project_id: string | null;
  created_at: string;
}
