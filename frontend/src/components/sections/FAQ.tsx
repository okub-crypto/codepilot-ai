function FAQ() {
  const faqs = [
    {
      question: "What is CodePilot AI?",
      answer:
        "CodePilot AI is an AI coding assistant: it answers questions about your code, proposes changes as reviewable diffs, and runs the result in a sandbox.",
    },
    {
      question: "Is CodePilot AI free?",
      answer:
        "Yes. The Free plan includes 50k tokens and 20 sandbox runs per month. Pro and Business raise those limits and add more projects.",
    },
    {
      question: "Who created CodePilot AI?",
      answer:
        "CodePilot AI was created by Benjamin Okubasu as a modern AI-powered software development platform.",
    },
    {
      question: "Which technologies are supported?",
      answer:
        "Uploads accept Python, TypeScript, JavaScript, Go, Rust, Java, C/C++, SQL, shell and the common config and markup formats. The sandbox runs Python and shell.",
    },
  ];

  return (
    <section className="bg-slate-900 py-24">
      <div className="mx-auto max-w-4xl px-6">
        <h2 className="text-center text-4xl font-bold text-white">
          Frequently Asked Questions
        </h2>

        <div className="mt-12 space-y-6">
          {faqs.map((faq) => (
            <div
              key={faq.question}
              className="rounded-xl border border-slate-700 p-6"
            >
              <h3 className="text-xl font-semibold text-cyan-400">
                {faq.question}
              </h3>

              <p className="mt-3 text-gray-300">
                {faq.answer}
              </p>
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}

export default FAQ;