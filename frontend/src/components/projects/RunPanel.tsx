import { useCallback, useState } from "react";

import sandboxApi from "../../api/sandbox";
import { normalizeError } from "../../api/errors";
import Alert from "../ui/Alert";
import Button from "../ui/Button";
import CodeBlock from "../CodeBlock";
import type { ExecutionRun } from "../../types/api";

type Props = {
  projectId: string;
  onError: (message: string | null) => void;
};

const STARTER = `def greet(name: str) -> str:
    return f"Hello, {name}!"


print(greet("CodePilot"))
`;

const STATUS_STYLES: Record<string, string> = {
  passed: "text-emerald-400",
  failed: "text-rose-400",
  timeout: "text-amber-400",
  error: "text-rose-400",
  running: "text-slate-300",
  queued: "text-slate-300",
};

export default function RunPanel({ projectId, onError }: Props) {
  const [code, setCode] = useState(STARTER);
  const [language, setLanguage] = useState<"python" | "bash">("python");
  const [running, setRunning] = useState(false);
  const [result, setResult] = useState<ExecutionRun | null>(null);
  const [failure, setFailure] = useState<string | null>(null);

  const run = useCallback(async () => {
    setRunning(true);
    setFailure(null);
    setResult(null);
    onError(null);
    try {
      const entry = language === "python" ? "main.py" : "main.sh";
      const execution = await sandboxApi.run({
        language,
        files: { [entry]: code },
        project_id: projectId,
      });
      setResult(execution);
    } catch (caught) {
      const normalized = normalizeError(caught);
      if (normalized.code === "sandbox_unavailable") {
        setFailure(
          "Code execution is not enabled on this deployment. An operator must start the stack with the sandbox overlay.",
        );
      } else if (normalized.code === "quota_exceeded") {
        setFailure("You have used all sandbox runs for this month. See Billing to upgrade.");
      } else {
        setFailure(normalized.message);
      }
    } finally {
      setRunning(false);
    }
  }, [code, language, projectId, onError]);

  return (
    <section className="space-y-4" aria-labelledby="run-heading">
      <div>
        <h3 id="run-heading" className="text-lg font-semibold text-white">
          Run code
        </h3>
        <p className="mt-1 text-sm text-slate-400">
          Executes in a throwaway container with no network access, a non-root user and hard
          memory, disk and time limits. Nothing is persisted between runs.
        </p>
      </div>

      {failure && <Alert variant="error">{failure}</Alert>}

      <div className="flex flex-wrap items-center gap-3">
        <label htmlFor="run-language" className="text-sm text-slate-300">
          Language
        </label>
        <select
          id="run-language"
          value={language}
          onChange={(event) => setLanguage(event.target.value as "python" | "bash")}
          className="rounded-lg border border-slate-700 bg-slate-900 px-3 py-2 text-sm text-white"
        >
          <option value="python">Python</option>
          <option value="bash">Bash</option>
        </select>
      </div>

      <label htmlFor="run-code" className="block text-sm text-slate-300">
        Source
      </label>
      <textarea
        id="run-code"
        value={code}
        onChange={(event) => setCode(event.target.value)}
        spellCheck={false}
        rows={12}
        className="w-full rounded-lg border border-slate-700 bg-slate-950 p-4 font-mono text-sm text-slate-100 focus:border-cyan-500 focus:outline-none"
      />

      <div className="flex items-center gap-3">
        <Button onClick={() => void run()} loading={running} disabled={running || !code.trim()}>
          {running ? "Running…" : "Run"}
        </Button>
        {result && (
          <p className="text-sm">
            <span className={STATUS_STYLES[result.status] ?? "text-slate-300"}>
              {result.status}
            </span>
            <span className="text-slate-500">
              {" "}
              · exit {result.exit_code ?? "—"} · {result.duration_ms} ms
            </span>
          </p>
        )}
      </div>

      {result && (
        <div className="space-y-3">
          {result.stdout && (
            <div>
              <h4 className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-400">
                stdout
              </h4>
              <CodeBlock code={result.stdout} language="text" />
            </div>
          )}
          {result.stderr && (
            <div>
              <h4 className="mb-1 text-xs font-semibold uppercase tracking-wide text-slate-400">
                stderr
              </h4>
              <CodeBlock code={result.stderr} language="text" />
            </div>
          )}
          {!result.stdout && !result.stderr && (
            <p className="text-sm text-slate-400">The program produced no output.</p>
          )}
          {result.output_truncated && (
            <p className="text-xs text-amber-400">Output was truncated at the configured limit.</p>
          )}
        </div>
      )}
    </section>
  );
}
