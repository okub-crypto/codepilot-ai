import { useCallback, useEffect, useRef, useState } from "react";

import { conversationsApi, streamMessage } from "../api/conversations";
import { normalizeError } from "../api/errors";
import type { AssistTask, ChatMessageOut } from "../types/api";

interface SendOptions {
  task?: AssistTask;
  regenerate?: boolean;
}

export interface ConversationChatState {
  messages: ChatMessageOut[];
  streamingText: string;
  pending: boolean;
  loading: boolean;
  error: string | null;
  contextFiles: string[];
  /** Resolves true when a reply was produced, false when it failed. */
  send: (content: string, options?: SendOptions) => Promise<boolean>;
  cancel: () => void;
  reload: () => Promise<void>;
}

/**
 * Owns one conversation's transcript and its in-flight stream.
 *
 * The optimistic user bubble is replaced by a reload on completion, so the
 * canonical order, ids and token counts always come from the server.
 */
export function useConversationChat(conversationId: string | null): ConversationChatState {
  const [messages, setMessages] = useState<ChatMessageOut[]>([]);
  const [streamingText, setStreamingText] = useState("");
  const [pending, setPending] = useState(false);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [contextFiles, setContextFiles] = useState<string[]>([]);

  const abortRef = useRef<AbortController | null>(null);
  const activeIdRef = useRef<string | null>(null);

  // Reset the transcript when switching conversations. Adjusting state during
  // render is the documented pattern for "reset state when a prop changes";
  // doing it in an effect would render the previous chat's messages first.
  const [trackedId, setTrackedId] = useState(conversationId);
  if (trackedId !== conversationId) {
    setTrackedId(conversationId);
    setMessages([]);
    setStreamingText("");
    setError(null);
    setContextFiles([]);
  }

  /** Re-read the transcript. Called from handlers and from the load effect. */
  const reload = useCallback(async () => {
    if (!conversationId) return;
    try {
      const detail = await conversationsApi.get(conversationId);
      setMessages(detail.messages);
      setError(null);
    } catch (caught) {
      setError(normalizeError(caught).message);
    }
  }, [conversationId]);

  // Load the transcript. State is only touched after the await so the effect
  // never triggers a synchronous render cascade.
  useEffect(() => {
    activeIdRef.current = conversationId;
    if (!conversationId) return;

    let cancelled = false;
    void (async () => {
      setLoading(true);
      try {
        const detail = await conversationsApi.get(conversationId);
        if (!cancelled) {
          setMessages(detail.messages);
          setError(null);
        }
      } catch (caught) {
        if (!cancelled) setError(normalizeError(caught).message);
      } finally {
        if (!cancelled) setLoading(false);
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [conversationId]);

  // Abort any in-flight stream when the conversation changes or on unmount.
  useEffect(() => {
    return () => {
      abortRef.current?.abort();
      abortRef.current = null;
    };
  }, [conversationId]);

  const cancel = useCallback(() => {
    abortRef.current?.abort();
  }, []);

  const send = useCallback(
    async (content: string, options: SendOptions = {}): Promise<boolean> => {
      const trimmed = content.trim();
      if (!conversationId || !trimmed || pending) return false;

      setError(null);
      setPending(true);
      setStreamingText("");

      // Show the user's message immediately.
      const optimistic: ChatMessageOut = {
        id: `optimistic-${Date.now()}`,
        role: "user",
        content: trimmed,
        sequence: Number.MAX_SAFE_INTEGER,
        model: null,
        finish_reason: null,
        token_count: 0,
        created_at: new Date().toISOString(),
      };
      setMessages((current) => [...current, optimistic]);

      const controller = new AbortController();
      abortRef.current = controller;

      let accumulated = "";
      let failed = false;
      try {
        for await (const event of streamMessage(
          conversationId,
          { content: trimmed, task: options.task, regenerate: options.regenerate },
          controller.signal,
        )) {
          if (event.type === "delta") {
            accumulated += event.text;
            setStreamingText(accumulated);
          } else if (event.type === "meta") {
            setContextFiles(event.contextFiles);
          } else if (event.type === "error") {
            failed = true;
            setError(event.message);
          }
        }
      } catch (caught) {
        if (!controller.signal.aborted) {
          failed = true;
          setError(normalizeError(caught).message);
        }
      } finally {
        abortRef.current = null;
        setStreamingText("");
        setPending(false);
        // Reconcile with the server, which persisted whatever was generated.
        if (activeIdRef.current === conversationId) {
          await reload();
        }
      }
      return !failed;
    },
    [conversationId, pending, reload],
  );

  return {
    messages,
    streamingText,
    pending,
    loading,
    error,
    contextFiles,
    send,
    cancel,
    reload,
  };
}
