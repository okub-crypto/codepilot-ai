import { Link } from "react-router-dom";

const PLATFORM_LINKS = [
  { label: "Features", to: "/#features" },
  { label: "How it works", to: "/#how-it-works" },
  { label: "Pricing", to: "/#pricing" },
  { label: "Dashboard", to: "/dashboard" },
];

const ACCOUNT_LINKS = [
  { label: "Create an account", to: "/register" },
  { label: "Sign in", to: "/login" },
  { label: "Reset password", to: "/forgot-password" },
  { label: "Billing", to: "/billing" },
];

function Footer() {
  return (
    <footer className="border-t border-slate-800 bg-slate-950 py-10">
      <div className="mx-auto max-w-7xl px-6">
        <div className="grid gap-8 md:grid-cols-4">
          <div>
            <h2 className="text-2xl font-bold text-cyan-400">CodePilot AI</h2>
            <p className="mt-3 text-gray-400">
              An AI coding assistant with repository context, reviewable diffs and sandboxed
              execution.
            </p>
          </div>

          <div>
            <h3 className="font-semibold text-white">Platform</h3>
            <ul className="mt-3 space-y-2 text-gray-400">
              {PLATFORM_LINKS.map((link) => (
                <li key={link.label}>
                  <Link to={link.to} className="hover:text-cyan-300">
                    {link.label}
                  </Link>
                </li>
              ))}
            </ul>
          </div>

          <div>
            <h3 className="font-semibold text-white">Account</h3>
            <ul className="mt-3 space-y-2 text-gray-400">
              {ACCOUNT_LINKS.map((link) => (
                <li key={link.label}>
                  <Link to={link.to} className="hover:text-cyan-300">
                    {link.label}
                  </Link>
                </li>
              ))}
            </ul>
          </div>

          <div>
            <h3 className="font-semibold text-white">Founder</h3>
            <p className="mt-3 text-gray-400">Benjamin Okubasu</p>
            <p className="text-gray-500">Computer Science Professional</p>
            <p className="text-gray-500">Kibabii University</p>
          </div>
        </div>

        <div className="mt-10 border-t border-slate-800 pt-6 text-center text-gray-500">
          © 2026 CodePilot AI. All rights reserved.
        </div>
      </div>
    </footer>
  );
}

export default Footer;
