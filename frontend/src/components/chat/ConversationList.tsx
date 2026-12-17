import { useState } from "react";

import type { Conversation } from "../../types/api";

type Props = {
  conversations: Conversation[];
  activeId: string | null;
  loading: boolean;
  onSelect: (id: string) => void;
  onCreate: () => void;
  onRename: (id: string, title: string) => Promise<void>;
  onDelete: (id: string) => Promise<void>;
  search: string;
  onSearchChange: (value: string) => void;
};

export default function ConversationList({
  conversations,
  activeId,
  loading,
  onSelect,
  onCreate,
  onRename,
  onDelete,
  search,
  onSearchChange,
}: Props) {
  const [editingId, setEditingId] = useState<string | null>(null);
  const [draftTitle, setDraftTitle] = useState("");
  const [confirmingId, setConfirmingId] = useState<string | null>(null);

  async function commitRename(id: string) {
    const title = draftTitle.trim();
    setEditingId(null);
    if (title) await onRename(id, title);
  }

  return (
    <div className="flex h-full flex-col border-r border-slate-800 bg-slate-900">
      <div className="space-y-3 border-b border-slate-800 p-3">
        <button
          type="button"
          onClick={onCreate}
          className="w-full rounded-lg bg-cyan-500 px-3 py-2 text-sm font-semibold text-slate-950 hover:bg-cyan-400 focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-300"
        >
          + New chat
        </button>
        <label className="sr-only" htmlFor="conversation-search">
          Search conversations
        </label>
        <input
          id="conversation-search"
          type="search"
          value={search}
          onChange={(event) => onSearchChange(event.target.value)}
          placeholder="Search chats…"
          className="w-full rounded-lg border border-slate-700 bg-slate-800 px-3 py-2 text-sm text-white placeholder:text-slate-500 focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400"
        />
      </div>

      <div className="flex-1 overflow-y-auto p-2" role="list" aria-busy={loading}>
        {loading && conversations.length === 0 && (
          <p className="p-3 text-sm text-slate-500" role="status">
            Loading conversations…
          </p>
        )}
        {!loading && conversations.length === 0 && (
          <p className="p-3 text-sm text-slate-500">No conversations yet.</p>
        )}

        {conversations.map((conversation) => {
          const isActive = conversation.id === activeId;
          return (
            <div
              key={conversation.id}
              role="listitem"
              className={`group mb-1 rounded-lg px-2 py-2 ${
                isActive ? "bg-slate-800" : "hover:bg-slate-800/60"
              }`}
            >
              {editingId === conversation.id ? (
                <form
                  onSubmit={(event) => {
                    event.preventDefault();
                    void commitRename(conversation.id);
                  }}
                >
                  <label className="sr-only" htmlFor={`rename-${conversation.id}`}>
                    Rename conversation
                  </label>
                  <input
                    id={`rename-${conversation.id}`}
                    autoFocus
                    value={draftTitle}
                    onChange={(event) => setDraftTitle(event.target.value)}
                    onBlur={() => void commitRename(conversation.id)}
                    onKeyDown={(event) => {
                      if (event.key === "Escape") setEditingId(null);
                    }}
                    className="w-full rounded border border-cyan-600 bg-slate-950 px-2 py-1 text-sm text-white focus:outline-none"
                  />
                </form>
              ) : (
                <div className="flex items-start gap-1">
                  <button
                    type="button"
                    onClick={() => onSelect(conversation.id)}
                    className="min-w-0 flex-1 truncate text-left text-sm text-slate-200 focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400"
                    title={conversation.title}
                  >
                    {conversation.title}
                  </button>

                  <button
                    type="button"
                    onClick={() => {
                      setEditingId(conversation.id);
                      setDraftTitle(conversation.title);
                    }}
                    aria-label={`Rename ${conversation.title}`}
                    className="rounded px-1 text-xs text-slate-500 opacity-0 transition group-hover:opacity-100 focus:opacity-100 focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400"
                  >
                    ✎
                  </button>

                  {confirmingId === conversation.id ? (
                    <span className="flex gap-1">
                      <button
                        type="button"
                        onClick={() => {
                          setConfirmingId(null);
                          void onDelete(conversation.id);
                        }}
                        className="rounded px-1 text-xs font-semibold text-red-400 focus:outline-none focus-visible:ring-2 focus-visible:ring-red-400"
                      >
                        Delete
                      </button>
                      <button
                        type="button"
                        onClick={() => setConfirmingId(null)}
                        className="rounded px-1 text-xs text-slate-400 focus:outline-none focus-visible:ring-2 focus-visible:ring-slate-400"
                      >
                        Cancel
                      </button>
                    </span>
                  ) : (
                    <button
                      type="button"
                      onClick={() => setConfirmingId(conversation.id)}
                      aria-label={`Delete ${conversation.title}`}
                      className="rounded px-1 text-xs text-slate-500 opacity-0 transition group-hover:opacity-100 focus:opacity-100 focus:outline-none focus-visible:ring-2 focus-visible:ring-red-400"
                    >
                      ✕
                    </button>
                  )}
                </div>
              )}
            </div>
          );
        })}
      </div>
    </div>
  );
}
