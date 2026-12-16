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
