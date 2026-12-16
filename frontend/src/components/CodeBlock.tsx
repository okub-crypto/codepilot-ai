import { useCallback, useEffect, useRef, useState } from "react";
import { PrismLight as SyntaxHighlighter } from "react-syntax-highlighter";
import { oneDark } from "react-syntax-highlighter/dist/esm/styles/prism";

import { registerLanguages } from "../lib/prism";

registerLanguages();

type Props = {
  code: string;
  language?: string;
};

const COPY_FEEDBACK_MS = 1600;

export default function CodeBlock({ code, language }: Props) {
  const [copied, setCopied] = useState(false);
  const [copyFailed, setCopyFailed] = useState(false);
  const timer = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    return () => {
      if (timer.current) clearTimeout(timer.current);
    };
  }, []);

  const copy = useCallback(async () => {
    try {
      await navigator.clipboard.writeText(code);
      setCopied(true);
      setCopyFailed(false);
    } catch {
      setCopyFailed(true);
    }
    if (timer.current) clearTimeout(timer.current);
    timer.current = setTimeout(() => {
      setCopied(false);
      setCopyFailed(false);
    }, COPY_FEEDBACK_MS);
  }, [code]);

  const label = language || "text";

  return (
    <div className="my-4 overflow-hidden rounded-xl border border-slate-700 bg-slate-950">
      <div className="flex items-center justify-between border-b border-slate-700 bg-slate-900 px-4 py-2">
        <span className="font-mono text-xs uppercase tracking-wider text-slate-400">
          {label}
        </span>
        <button
          type="button"
          onClick={copy}
          aria-label={copied ? "Code copied to clipboard" : "Copy code to clipboard"}
          className="rounded-md px-2 py-1 text-xs font-medium text-slate-300 transition hover:bg-slate-700 hover:text-white focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400"
        >
          {copied ? "Copied" : copyFailed ? "Press Ctrl+C" : "Copy"}
        </button>
      </div>
      <SyntaxHighlighter
        language={label}
        style={oneDark}
        PreTag="div"
        customStyle={{
          margin: 0,
          background: "transparent",
          padding: "1rem",
          fontSize: "0.875rem",
          lineHeight: 1.6,
        }}
        codeTagProps={{ style: { fontFamily: "ui-monospace, SFMono-Regular, monospace" } }}
      >
        {code}
      </SyntaxHighlighter>
    </div>
  );
}
