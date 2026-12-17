import { useRef, useState, type KeyboardEvent } from "react";

import Button from "../ui/Button";
import type { AssistTask } from "../../types/api";

const TASKS: { value: AssistTask; label: string }[] = [
  { value: "chat", label: "Chat" },
  { value: "explain", label: "Explain code" },
  { value: "generate", label: "Write code" },
  { value: "debug", label: "Debug" },
  { value: "refactor", label: "Refactor" },
  { value: "document", label: "Document" },
  { value: "tests", label: "Write tests" },
  { value: "review", label: "Review" },
];

const MAX_CHARS = 32_000;

type Props = {
  /** Resolves false when the reply failed, so the draft can be restored. */
  onSend: (content: string, task: AssistTask) => Promise<boolean>;
  onCancel: () => void;
  pending: boolean;
  disabled?: boolean;
};

export default function Composer({ onSend, onCancel, pending, disabled }: Props) {
  const [value, setValue] = useState("");
  const [task, setTask] = useState<AssistTask>("chat");
  const textareaRef = useRef<HTMLTextAreaElement>(null);

  const canSend = value.trim().length > 0 && !pending && !disabled;

  async function submit() {
    if (!canSend) return;
    const submitted = value;
    setValue("");
    textareaRef.current?.focus();

    const delivered = await onSend(submitted, task);
    if (!delivered) {
      // Keep the user's words: a failed turn should not cost them the prompt.
      setValue((current) => current || submitted);
    }
  }

  function handleKeyDown(event: KeyboardEvent<HTMLTextAreaElement>) {
    // Enter sends; Shift+Enter inserts a newline.
    if (event.key === "Enter" && !event.shiftKey) {
      event.preventDefault();
      submit();
    }
  }

  return (
    <div className="border-t border-slate-800 bg-slate-900 p-3">
      <div className="mb-2 flex flex-wrap items-center gap-2">
        <label htmlFor="task-mode" className="text-xs font-medium text-slate-400">
          Mode
        </label>
        <select
          id="task-mode"
          value={task}
          onChange={(event) => setTask(event.target.value as AssistTask)}
          className="rounded-md border border-slate-700 bg-slate-800 px-2 py-1 text-xs text-slate-200 focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400"
        >
          {TASKS.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </select>
      </div>

      <label htmlFor="composer-input" className="sr-only">
        Message CodePilot AI
      </label>
      <textarea
        id="composer-input"
        ref={textareaRef}
        value={value}
        onChange={(event) => setValue(event.target.value.slice(0, MAX_CHARS))}
        onKeyDown={handleKeyDown}
        rows={3}
        placeholder="Ask a question, paste code, or describe what to build…"
        aria-describedby="composer-hint"
        className="w-full resize-y rounded-lg border border-slate-700 bg-slate-800 px-3 py-2 text-sm text-white placeholder:text-slate-500 focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400"
      />

      <div className="mt-2 flex items-center justify-between gap-3">
        <p id="composer-hint" className="text-xs text-slate-500">
          Enter to send · Shift+Enter for a new line
          {value.length > MAX_CHARS * 0.9 && (
            <span className="ml-2 text-amber-400">
              {value.length}/{MAX_CHARS}
            </span>
          )}
        </p>

        {pending ? (
          <Button variant="secondary" onClick={onCancel}>
            Stop
          </Button>
        ) : (
          <Button onClick={() => void submit()} disabled={!canSend}>
            Send
          </Button>
        )}
      </div>
    </div>
  );
}
