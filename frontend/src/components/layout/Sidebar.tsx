import { NavLink } from "react-router-dom";

const NAV_ITEMS = [
  { to: "/dashboard", label: "Dashboard", icon: "▦" },
  { to: "/projects", label: "Projects", icon: "🗂" },
  { to: "/ai", label: "AI Assistant", icon: "✦" },
  { to: "/billing", label: "Billing", icon: "◈" },
];

export default function Sidebar() {
  return (
    <aside
      aria-label="Workspace"
      className="hidden w-64 shrink-0 border-r border-slate-800 bg-slate-900 p-4 md:block"
    >
      <NavLink
        to="/dashboard"
        className="mb-8 block px-2 text-xl font-bold text-cyan-400 focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400"
      >
        CodePilot AI
      </NavLink>

      <nav className="space-y-1">
        {NAV_ITEMS.map((item) => (
          <NavLink
            key={item.to}
            to={item.to}
            className={({ isActive }) =>
              `flex items-center gap-3 rounded-lg px-3 py-2.5 text-sm font-medium transition focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400 ${
                isActive
                  ? "bg-cyan-500/15 text-cyan-300"
                  : "text-slate-300 hover:bg-slate-800 hover:text-white"
              }`
            }
          >
            <span aria-hidden="true">{item.icon}</span>
            {item.label}
          </NavLink>
        ))}
      </nav>
    </aside>
  );
}
