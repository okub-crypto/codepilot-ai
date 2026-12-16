import { Link } from "react-router-dom";

function Hero() {
  return (
    <section className="flex flex-col items-center justify-center bg-gradient-to-br from-slate-950 via-slate-900 to-cyan-950 px-6 py-24 text-center">
      <span className="mb-4 rounded-full bg-cyan-500/20 px-4 py-2 text-cyan-400">
        AI-Powered Development Workspace
      </span>

      <h1 className="max-w-4xl text-5xl font-extrabold leading-tight text-white md:text-7xl">
        Build Software Faster with
        <span className="text-cyan-400"> CodePilot AI</span>
      </h1>

      <p className="mt-6 max-w-2xl text-lg text-gray-300">
        Ask questions about your code, generate and refactor it in eight task modes, review every
        change as a unified diff, and run it in a locked-down sandbox — all from one workspace.
      </p>

      <div className="mt-10 flex flex-wrap justify-center gap-4">
        <Link
          to="/register"
          className="rounded-lg bg-cyan-500 px-6 py-3 font-semibold text-slate-950 transition hover:bg-cyan-400 focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-300"
        >
          Get started free
        </Link>

        <a
          href="#how-it-works"
          className="rounded-lg border border-gray-500 px-6 py-3 text-white transition hover:bg-slate-800 focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-300"
        >
          See how it works
        </a>
      </div>
    </section>
  );
}

export default Hero;
