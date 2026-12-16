import { useState } from "react";

import { normalizeError } from "../../api/errors";
import { projectsApi } from "../../api/projects";
import Button from "../ui/Button";
import type { ContextPreview } from "../../types/api";

type Props = {
  projectId: string;
  onError: (message: string) => void;
};

export default function ContextPanel({ projectId, onError }: Props) {
  const [query, setQuery] = useState("");
  const [preview, setPreview] = useState<ContextPreview | null>(null);
  const [loading, setLoading] = useState(false);

  async function run() {
    if (!query.trim()) return;
    setLoading(true);
    try {
      setPreview(await projectsApi.contextPreview(projectId, query.trim()));
    } catch (caught) {
      onError(normalizeError(caught).message);
    } finally {
      setLoading(false);
    }
  }

  return (
    <section aria-label="Context preview" className="space-y-4">
      <div className="rounded-xl border border-slate-800 bg-slate-900 p-5">
        <label htmlFor="context-query" className="block text-sm font-medium text-slate-200">
          Preview what the AI would receive
        </label>
        <p className="mt-1 text-xs text-slate-500">
          Enter a question to see which files would be injected as context.
        </p>
        <div className="mt-3 flex flex-wrap gap-2">
          <input
            id="context-query"
            value={query}
            onChange={(event) => setQuery(event.target.value)}
            onKeyDown={(event) => {
              if (event.key === "Enter") {
                event.preventDefault();
                void run();
              }
            }}
            placeholder="How does authentication work?"
            className="min-w-0 flex-1 rounded-lg border border-slate-700 bg-slate-800 px-3 py-2 text-sm text-white placeholder:text-slate-500 focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400"
          />
          <Button onClick={() => void run()} loading={loading} disabled={!query.trim()}>
            Preview
          </Button>
        </div>
      </div>

      {preview && (
        <div className="space-y-3">
          <p className="text-xs text-slate-500">
            {preview.files.length} file(s), {preview.total_chars.toLocaleString()} characters
          </p>
          {preview.files.map((file) => (
            <details key={file.path} className="rounded-xl border border-slate-800 bg-slate-900 p-4">
              <summary className="cursor-pointer text-sm font-medium text-slate-200">
                {file.path} <span className="text-xs text-slate-500">({file.language})</span>
              </summary>
              <pre className="mt-3 max-h-64 overflow-auto rounded-lg bg-slate-950 p-3 text-xs text-slate-300">
                {file.content}
              </pre>
            </details>
          ))}
          {preview.files.length === 0 && (
            <p className="text-sm text-slate-500">
              No files matched. Upload files or try different wording.
            </p>
          )}
        </div>
      )}
    </section>
  );
}
