const FEATURES = [
  {
    title: "Eight task modes",
    description:
      "Chat, explain, generate, debug, refactor, document, tests and review. Each mode uses its own system prompt, so the answer matches the job.",
  },
  {
    title: "Repository context",
    description:
      "Upload source files once. Every question retrieves the most relevant ones and cites them above the answer.",
  },
  {
    title: "Reviewable diffs",
    description:
      "Code changes arrive as unified diffs. Preview, then apply them file by file — nothing is written without your say-so.",
  },
  {
    title: "Sandboxed runs",
    description:
      "Execute code with no network, a read-only root filesystem, a non-root user and hard CPU, memory and time limits.",
  },
];

function Features() {
  return (
    <section id="features" className="bg-slate-950 px-8 py-20">
      <h2 className="mb-4 text-center text-4xl font-bold text-white">What it does</h2>
      <p className="mx-auto mb-12 max-w-2xl text-center text-gray-400">
        Four capabilities, each backed by code in this repository.
      </p>

      <div className="mx-auto grid max-w-7xl gap-8 md:grid-cols-2 lg:grid-cols-4">
        {FEATURES.map((feature) => (
          <div key={feature.title} className="rounded-xl bg-slate-800 p-6">
            <h3 className="mb-4 text-xl font-semibold text-cyan-400">{feature.title}</h3>
            <p className="text-gray-300">{feature.description}</p>
          </div>
        ))}
      </div>
    </section>
  );
}

export default Features;
