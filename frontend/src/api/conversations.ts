import { API_BASE_URL } from "./api";
import client, { refreshAccessToken } from "./client";
import { normalizeError } from "./errors";
import { parseSseStream } from "../lib/sse";
import { tokenStore } from "../lib/tokenStore";
import type { AssistTask, Conversation, ConversationDetail } from "../types/api";

export interface SendMessagePayload {
  content: string;
  task?: AssistTask;
  model?: string;
  regenerate?: boolean;
  use_project_context?: boolean;
}

export type StreamEvent =
  | { type: "meta"; model: string; historyTruncated: boolean; contextFiles: string[] }
  | { type: "delta"; text: string }
  | {
      type: "usage";
      promptTokens: number;
      completionTokens: number;
      totalTokens: number;
      estimated: boolean;
    }
  | {
      type: "done";
      messageId: string | null;
      finishReason: string | null;
      cancelled: boolean;
    }
  | { type: "error"; code: string; message: string };

export const conversationsApi = {
  async list(search?: string): Promise<Conversation[]> {
    const { data } = await client.get<Conversation[]>("/api/v1/conversations", {
      params: search ? { search } : undefined,
    });
    return data;
  },

  async create(payload: { title?: string; project_id?: string } = {}): Promise<Conversation> {
    const { data } = await client.post<Conversation>("/api/v1/conversations", payload);
    return data;
  },

  async get(id: string): Promise<ConversationDetail> {
    const { data } = await client.get<ConversationDetail>(`/api/v1/conversations/${id}`);
    return data;
  },

  async rename(id: string, title: string): Promise<Conversation> {
    const { data } = await client.patch<Conversation>(`/api/v1/conversations/${id}`, { title });
    return data;
  },

  async remove(id: string): Promise<void> {
    await client.delete(`/api/v1/conversations/${id}`);
  },
};

function toStreamEvent(frame: { event: string; data: unknown }): StreamEvent | null {
  const raw = frame.data as Record<string, unknown>;
  switch (frame.event) {
    case "meta":
      return {
        type: "meta",
        model: String(raw.model ?? ""),
        historyTruncated: Boolean(raw.history_truncated),
        contextFiles: Array.isArray(raw.context_files) ? (raw.context_files as string[]) : [],
      };
    case "delta":
      return { type: "delta", text: String(raw.text ?? "") };
    case "usage":
      return {
        type: "usage",
        promptTokens: Number(raw.prompt_tokens ?? 0),
        completionTokens: Number(raw.completion_tokens ?? 0),
        totalTokens: Number(raw.total_tokens ?? 0),
        estimated: Boolean(raw.estimated),
      };
    case "done":
      return {
        type: "done",
        messageId: raw.message_id ? String(raw.message_id) : null,
        finishReason: raw.finish_reason ? String(raw.finish_reason) : null,
        cancelled: Boolean(raw.cancelled),
      };
    case "error":
      return {
        type: "error",
        code: String(raw.code ?? "stream_failed"),
        message: String(raw.message ?? "The response was interrupted."),
      };
    default:
      return null;
  }
}

async function postStream(
  conversationId: string,
  payload: SendMessagePayload,
  signal: AbortSignal,
  token: string | null,
): Promise<Response> {
  return fetch(`${API_BASE_URL}/api/v1/conversations/${conversationId}/messages/stream`, {
    method: "POST",
    headers: {
      "Content-Type": "application/json",
      Accept: "text/event-stream",
      ...(token ? { Authorization: `Bearer ${token}` } : {}),
    },
    body: JSON.stringify({
      content: payload.content,
      task: payload.task ?? "chat",
      model: payload.model,
      regenerate: payload.regenerate ?? false,
      use_project_context: payload.use_project_context ?? true,
    }),
    signal,
  });
}

/**
 * Streams an assistant reply.
 *
 * The access token can expire mid-session, so a 401 triggers one refresh and
 * a retry rather than surfacing a spurious error.
 */
export async function* streamMessage(
  conversationId: string,
  payload: SendMessagePayload,
  signal: AbortSignal,
): AsyncGenerator<StreamEvent> {
  let response = await postStream(conversationId, payload, signal, tokenStore.getAccess());

  if (response.status === 401) {
    const refreshed = await refreshAccessToken();
    if (refreshed) {
      response = await postStream(conversationId, payload, signal, refreshed);
    }
  }

  if (!response.ok) {
    const body: unknown = await response.json().catch(() => null);
    const normalized = normalizeError({
      isAxiosError: true,
      response: { status: response.status, data: body },
      message: "Request failed",
    });
    throw Object.assign(new Error(normalized.message), { code: normalized.code });
  }

  if (!response.body) {
    throw new Error("The server returned an empty stream.");
  }

  for await (const frame of parseSseStream(response.body)) {
    const event = toStreamEvent(frame);
    if (event) yield event;
  }
}
