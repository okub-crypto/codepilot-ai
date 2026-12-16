import type { ReactNode } from "react";

type Variant = "error" | "success" | "info" | "warning";

const STYLES: Record<Variant, string> = {
  error: "border-red-800 bg-red-950/60 text-red-100",
  success: "border-emerald-800 bg-emerald-950/60 text-emerald-100",
  info: "border-cyan-800 bg-cyan-950/60 text-cyan-100",
  warning: "border-amber-800 bg-amber-950/60 text-amber-100",
};

type Props = {
  variant?: Variant;
  children: ReactNode;
  /** `alert` interrupts a screen reader immediately; use for failures. */
  live?: "polite" | "assertive";
};

export default function Alert({ variant = "info", children, live = "polite" }: Props) {
  return (
    <div
      role={variant === "error" ? "alert" : "status"}
      aria-live={live}
      className={`rounded-lg border px-4 py-3 text-sm ${STYLES[variant]}`}
    >
      {children}
    </div>
  );
}
