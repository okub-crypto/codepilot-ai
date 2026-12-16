const STEPS = [
  { title: "Create a project", detail: "Add the repository files the assistant should know about." },
  { title: "Ask for a change", detail: "Pick a task mode and describe what you want in plain English." },
  { title: "Review the diff", detail: "Check the unified diff, then apply it to the file." },
  { title: "Run it", detail: "Execute the result in the sandbox and read the output." },
];

function HowItWorks() {
  return (
    <section id="how-it-works" className="bg-slate-950 px-8 py-20">
      <h2 className="mb-12 text-center text-4xl font-bold text-white">How It Works</h2>

      <div className="mx-auto grid max-w-7xl gap-6 md:grid-cols-4">
        {STEPS.map((step, index) => (
          <div key={step.title} className="rounded-xl bg-slate-800 p-6 text-center shadow-lg">
            <div className="mb-4 text-4xl font-bold text-cyan-400">{index + 1}</div>
            <h3 className="text-xl font-semibold text-white">{step.title}</h3>
            <p className="mt-3 text-sm text-gray-400">{step.detail}</p>
          </div>
        ))}
      </div>
    </section>
  );
}

export default HowItWorks;
