import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import UsageMeter from "./UsageMeter";

describe("UsageMeter", () => {
  it("renders used and limit values", () => {
    render(<UsageMeter label="AI tokens" used={2500} limit={50000} unit="tokens" />);
    expect(screen.getByText("2.5k / 50k tokens")).toBeInTheDocument();
  });

  it("exposes progressbar semantics for screen readers", () => {
    render(<UsageMeter label="AI requests" used={10} limit={200} unit="requests" />);
    const bar = screen.getByRole("progressbar", { name: "AI requests" });
    expect(bar).toHaveAttribute("aria-valuenow", "10");
    expect(bar).toHaveAttribute("aria-valuemax", "200");
  });

  it("warns when the limit is reached", () => {
    render(<UsageMeter label="Sandbox runs" used={20} limit={20} unit="runs" />);
    expect(screen.getByText(/Limit reached/)).toBeInTheDocument();
  });

  it("does not divide by zero when a limit is zero", () => {
    render(<UsageMeter label="AI tokens" used={0} limit={0} />);
    expect(screen.getByRole("progressbar")).toBeInTheDocument();
  });
});
