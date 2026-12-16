import { Link } from "react-router-dom";

function CTA() {
  return (
    <section className="bg-gradient-to-r from-cyan-600 to-blue-700 py-20">
      <div className="mx-auto max-w-5xl px-6 text-center">
        <h2 className="text-4xl font-bold text-white">Start with your own code</h2>

        <p className="mx-auto mt-6 max-w-2xl text-lg text-cyan-100">
          Create a free account, upload a few files, and ask the assistant what they do. The free
          plan needs no payment details.
        </p>

        <div className="mt-10 flex flex-col justify-center gap-4 sm:flex-row">
          <Link
            to="/register"
            className="rounded-lg bg-white px-8 py-3 font-semibold text-cyan-700 transition hover:bg-gray-100 focus:outline-none focus-visible:ring-2 focus-visible:ring-white"
          >
            Create an account
          </Link>

          <Link
            to="/login"
            className="rounded-lg border border-white px-8 py-3 font-semibold text-white transition hover:bg-white hover:text-cyan-700 focus:outline-none focus-visible:ring-2 focus-visible:ring-white"
          >
            Sign in
          </Link>
        </div>
      </div>
    </section>
  );
}

export default CTA;
