import { memo } from "react";
import ReactMarkdown, { type Components } from "react-markdown";
import remarkGfm from "remark-gfm";

import CodeBlock from "./CodeBlock";
import { normalizeLanguage } from "../lib/prism";

type Props = {
  sender: string;
  text: string;
  isStreaming?: boolean;
};

/**
 * react-markdown v10 removed the `inline` flag, so block vs. inline code is
 * detected from the `language-*` class or from the content spanning lines.
 * `node` is react-markdown's internal AST handle and must not reach the DOM.
 */
const markdownComponents: Components = {
  code({ className, children, node: _node, ...rest }) {
    const content = String(children).replace(/\n$/, "");
    const match = /language-([\w+#-]+)/.exec(className ?? "");
    const isBlock = Boolean(match) || content.includes("\n");

    if (!isBlock) {
      return (
        <code
          className="rounded bg-slate-900 px-1.5 py-0.5 font-mono text-[0.9em] text-cyan-200"
          {...rest}
        >
          {children}
        </code>
      );
    }

    return <CodeBlock code={content} language={normalizeLanguage(match?.[1])} />;
  },
  a({ children, ...rest }) {
    return (
      <a
        {...rest}
        target="_blank"
        rel="noopener noreferrer nofollow"
        className="text-cyan-400 underline underline-offset-2 hover:text-cyan-300"
      >
        {children}
      </a>
    );
  },
  table({ children }) {
    return (
      <div className="my-4 overflow-x-auto">
        <table className="min-w-full border-collapse text-sm">{children}</table>
      </div>
    );
  },
  th({ children }) {
    return (
      <th className="border border-slate-700 bg-slate-800 px-3 py-2 text-left font-semibold">
        {children}
      </th>
    );
  },
  td({ children }) {
    return <td className="border border-slate-700 px-3 py-2 align-top">{children}</td>;
  },
  ul({ children }) {
    return <ul className="my-3 list-disc space-y-1 pl-6">{children}</ul>;
  },
  ol({ children }) {
    return <ol className="my-3 list-decimal space-y-1 pl-6">{children}</ol>;
  },
  p({ children }) {
    return <p className="my-2 leading-relaxed first:mt-0 last:mb-0">{children}</p>;
  },
};

function MessageBubble({ sender, text, isStreaming = false }: Props) {
  const isUser = sender === "You";
  const isSystem = sender === "System";

  const container = isUser
    ? "bg-cyan-700 text-white"
    : isSystem
      ? "bg-amber-950/60 text-amber-100 ring-1 ring-amber-800"
      : "bg-slate-800 text-slate-100";

  return (
    <div className={`mb-5 flex ${isUser ? "justify-end" : "justify-start"}`}>
      <div className={`max-w-[85%] rounded-2xl px-4 py-3 md:max-w-[75%] ${container}`}>
        <p className="mb-2 text-xs font-bold uppercase tracking-wide opacity-70">
          {sender}
          {isStreaming && <span className="ml-2 animate-pulse">●</span>}
        </p>
        <div className="prose-invert text-sm break-words">
          <ReactMarkdown remarkPlugins={[remarkGfm]} components={markdownComponents}>
            {text}
          </ReactMarkdown>
        </div>
      </div>
    </div>
  );
}

export default memo(MessageBubble);
