import { useCallback, useEffect, useRef, useState } from "react";

import { conversationsApi } from "../../api/conversations";
import { normalizeError } from "../../api/errors";
import Composer from "../../components/chat/Composer";
import ConversationList from "../../components/chat/ConversationList";
import Sidebar from "../../components/layout/Sidebar";
import TopBar from "../../components/layout/TopBar";
import MessageBubble from "../../components/MessageBubble";
import Alert from "../../components/ui/Alert";
import Button from "../../components/ui/Button";
import { useAiAvailability } from "../../hooks/useAiAvailability";
import { useConversationChat } from "../../hooks/useConversationChat";
import type { AssistTask, Conversation } from "../../types/api";

export default function AIPage() {
  const [conversations, setConversations] = useState<Conversation[]>([]);
  const [activeId, setActiveId] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [listLoading, setListLoading] = useState(true);
  const [listError, setListError] = useState<string | null>(null);
  const scrollRef = useRef<HTMLDivElement>(null);

  const chat = useConversationChat(activeId);
  const ai = useAiAvailability();

  const loadConversations = useCallback(async (term: string) => {
    setListLoading(true);
    try {
      const items = await conversationsApi.list(term || undefined);
      setConversations(items);
      setListError(null);
      return items;
    } catch (caught) {
      setListError(normalizeError(caught).message);
      return [];
    } finally {
      setListLoading(false);
    }
  }, []);

  // Initial load: open the most recent conversation, or start one.
  useEffect(() => {
    let cancelled = false;

    (async () => {
      const items = await loadConversations("");
      if (cancelled) return;
      if (items.length > 0) {
        setActiveId(items[0].id);
      } else {
        try {
          const created = await conversationsApi.create({});
          if (!cancelled) {
            setConversations([created]);
            setActiveId(created.id);
          }
        } catch (caught) {
          if (!cancelled) setListError(normalizeError(caught).message);
        }
      }
    })();

    return () => {
      cancelled = true;
    };
  }, [loadConversations]);

  // Debounced server-side search.
  useEffect(() => {
    const timer = setTimeout(() => {
      void loadConversations(search);
    }, 300);
    return () => clearTimeout(timer);
  }, [search, loadConversations]);

  // Keep the newest message in view as tokens arrive.
  useEffect(() => {
    const node = scrollRef.current;
    if (node) node.scrollTop = node.scrollHeight;
  }, [chat.messages, chat.streamingText]);

  async function handleCreate() {
    try {
      const created = await conversationsApi.create({});
      setConversations((current) => [created, ...current]);
      setActiveId(created.id);
    } catch (caught) {
      setListError(normalizeError(caught).message);
    }
  }

  async function handleRename(id: string, title: string) {
    try {
      const updated = await conversationsApi.rename(id, title);
      setConversations((current) =>
        current.map((item) => (item.id === id ? { ...item, title: updated.title } : item)),
      );
    } catch (caught) {
      setListError(normalizeError(caught).message);
    }
  }

  async function handleDelete(id: string) {
    try {
      await conversationsApi.remove(id);
      const remaining = conversations.filter((item) => item.id !== id);
      setConversations(remaining);
      if (activeId === id) setActiveId(remaining[0]?.id ?? null);
    } catch (caught) {
      setListError(normalizeError(caught).message);
    }
  }

  async function handleSend(content: string, task: AssistTask): Promise<boolean> {
    const delivered = await chat.send(content, { task });
    // Refresh titles, since the first message names the conversation.
    void loadConversations(search);
    return delivered;
  }

  function handleRegenerate() {
    const lastUser = [...chat.messages].reverse().find((message) => message.role === "user");
    if (lastUser) void chat.send(lastUser.content, { regenerate: true });
  }

  const lastUserMessage = [...chat.messages].reverse().find((m) => m.role === "user");

  const hasMessages = chat.messages.length > 0 || chat.streamingText.length > 0;
  const activeConversation = conversations.find((item) => item.id === activeId);

  return (
    <div className="flex min-h-screen bg-slate-950">
      <Sidebar />

      <div className="flex min-w-0 flex-1 flex-col">
        <TopBar title="AI Assistant" />

        <div className="flex min-h-0 flex-1">
          <div className="hidden w-72 shrink-0 lg:block">
            <ConversationList
              conversations={conversations}
              activeId={activeId}
              loading={listLoading}
              onSelect={setActiveId}
              onCreate={handleCreate}
              onRename={handleRename}
              onDelete={handleDelete}
              search={search}
              onSearchChange={setSearch}
            />
          </div>

          <div className="flex min-w-0 flex-1 flex-col">
            <div className="flex items-center justify-between gap-3 border-b border-slate-800 px-4 py-2">
              <div className="min-w-0">
                <h2 className="truncate text-sm font-semibold text-slate-200">
                  {activeConversation?.title ?? "New chat"}
                </h2>
                {chat.contextFiles.length > 0 && (
                  <p className="truncate text-xs text-slate-500">
                    Context: {chat.contextFiles.join(", ")}
                  </p>
                )}
              </div>

              <div className="flex items-center gap-2">
                {/* The conversation list is hidden below lg, so small screens
                    need a picker of their own. */}
                <select
                  aria-label="Conversation"
                  className="max-w-[10rem] truncate rounded-lg border border-slate-700 bg-slate-800 px-2 py-1 text-xs text-slate-200 lg:hidden"
                  value={activeId ?? ""}
                  onChange={(event) => {
                    if (event.target.value === "__new__") void handleCreate();
                    else setActiveId(event.target.value);
                  }}
                >
                  {conversations.map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.title}
                    </option>
                  ))}
                  <option value="__new__">+ New chat</option>
                </select>

                {!chat.pending && chat.messages.some((m) => m.role === "assistant") && (
                  <Button variant="ghost" onClick={handleRegenerate}>
                    Regenerate
                  </Button>
                )}
              </div>
            </div>

            <div
              ref={scrollRef}
              className="flex-1 overflow-y-auto p-4"
              aria-live="polite"
              aria-busy={chat.pending}
            >
              {listError && (
                <div className="mb-4">
                  <Alert variant="error">{listError}</Alert>
                </div>
              )}
              {ai.configured === false && (
                <div className="mb-4">
                  <Alert variant="warning">
                    No AI provider is configured on this deployment, so replies cannot be
                    generated. Set{" "}
                    {ai.provider ? `${ai.provider.toUpperCase()}_API_KEY` : "an API key"} for the
                    backend and reload this page. History, projects and the sandbox keep working.
                  </Alert>
                </div>
              )}

              {chat.error && (
                <div className="mb-4 space-y-2">
                  <Alert variant="error">{chat.error}</Alert>
                  {lastUserMessage && !chat.pending && (
                    <Button
                      variant="secondary"
                      onClick={() => void chat.send(lastUserMessage.content)}
                    >
                      Retry
                    </Button>
                  )}
                </div>
              )}

              {!hasMessages && !chat.loading && (
                <div className="mx-auto mt-10 max-w-md text-center">
                  <p className="text-lg font-semibold text-slate-200">
                    What are we building?
                  </p>
                  <p className="mt-2 text-sm text-slate-400">
                    Paste code to explain or debug, describe a feature to implement, or ask
                    for tests. Pick a mode below to shape the answer.
                  </p>
                </div>
              )}

              {chat.messages.map((message) => (
                <MessageBubble
                  key={message.id}
                  sender={message.role === "user" ? "You" : "CodePilot AI"}
                  text={message.content}
                />
              ))}

              {chat.pending && (
                <MessageBubble
                  sender="CodePilot AI"
                  text={chat.streamingText || "_Thinking…_"}
                  isStreaming
                />
              )}
            </div>

            <Composer
              onSend={handleSend}
              onCancel={chat.cancel}
              pending={chat.pending}
              disabled={!activeId}
            />
          </div>
        </div>
      </div>
    </div>
  );
}
