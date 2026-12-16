const CAPABILITIES = [
  {
    title: "Eight task modes",
    detail:
      "Chat, explain, generate, debug, refactor, document, tests and review — each with its own prompt.",
  },
  {
    title: "Repository context",
    detail: "Upload files once; the assistant retrieves the relevant parts of them per question.",
  },
  {
    title: "Reviewable diffs",
    detail: "Every code change arrives as a unified diff you apply file by file.",
  },
  {
    title: "Sandboxed runs",
    detail: "Execute generated code with no network, a non-root user and hard resource limits.",
  },
];

/**
 * Replaces the previous invented adoption metrics. Nothing here is a statistic
 * about other users; each item describes a capability that exists in this
 * repository.
 */
function Stats() {
  return (
    <section className="bg-slate-950 px-8 py-20">
      <h2 className="mb-4 text-center text-3xl font-bold text-white sm:text-4xl">
        What the assistant actually does
      </h2>
      <p className="mx-auto mb-12 max-w-2xl text-center text-gray-400">
        No adoption numbers to show — this is a new product. Here is the feature set, and the
        code that implements it is in this repository.
      </p>

      <div className="grid gap-6 md:grid-cols-2 lg:grid-cols-4">
        {CAPABILITIES.map((item) => (
          <div key={item.title} className="rounded-xl bg-slate-800 p-6 shadow-lg">
            <h3 className="text-lg font-semibold text-cyan-400">{item.title}</h3>
            <p className="mt-3 text-sm text-gray-300">{item.detail}</p>
          </div>
        ))}
      </div>
    </section>
  );
}

export default Stats;
