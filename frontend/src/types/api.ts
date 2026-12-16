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
