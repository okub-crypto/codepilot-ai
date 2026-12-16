export interface NavItem {
  to: string;
  label: string;
  icon: string;
}

export const NAV_ITEMS: NavItem[] = [
  { to: "/dashboard", label: "Dashboard", icon: "▦" },
  { to: "/projects", label: "Projects", icon: "🗂" },
  { to: "/ai", label: "AI Assistant", icon: "✦" },
  { to: "/billing", label: "Billing", icon: "◈" },
];
