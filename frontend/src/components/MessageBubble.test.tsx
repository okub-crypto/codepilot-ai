import { render, screen } from "@testing-library/react";
import { describe, expect, it } from "vitest";

import MessageBubble from "./MessageBubble";

describe("MessageBubble markdown rendering", () => {
  it("renders plain prose", () => {
    render(<MessageBubble sender="CodePilot AI" text="Hello **world**" />);
    expect(screen.getByText("world")).toBeInTheDocument();
  });

  it("never leaks react-markdown's internal node prop into the DOM", () => {
    // Regression: spreading rest props onto <code> produced node="[object Object]".
    const { container } = render(
      <MessageBubble sender="CodePilot AI" text={"Use `npm run build` to compile."} />,
    );
    expect(container.innerHTML).not.toContain("node=");
  });

  it("renders a language-tagged fence as a highlighted code block with a copy button", () => {
    const md = "```python\nprint('hello')\n```";
    const { container } = render(<MessageBubble sender="CodePilot AI" text={md} />);
    expect(screen.getByRole("button", { name: /copy code/i })).toBeInTheDocument();
    expect(screen.getByText("python")).toBeInTheDocument();
    expect(container.textContent).toContain("print");
  });

  it("renders a bare fence as a block, not inline code", () => {
    const md = "```\nline one\nline two\n```";
    const { container } = render(<MessageBubble sender="CodePilot AI" text={md} />);
    expect(screen.getByRole("button", { name: /copy code/i })).toBeInTheDocument();
    expect(container.textContent).toContain("line one");
  });

  it("keeps inline code inline", () => {
    const { container } = render(<MessageBubble sender="CodePilot AI" text={"a `x` b"} />);
    expect(container.querySelector("pre")).toBeNull();
    expect(screen.queryByRole("button", { name: /copy code/i })).not.toBeInTheDocument();
  });

  it("opens links safely", () => {
    render(<MessageBubble sender="CodePilot AI" text="[docs](https://example.com)" />);
    const link = screen.getByRole("link");
    expect(link).toHaveAttribute("target", "_blank");
    expect(link.getAttribute("rel")).toContain("noopener");
  });

  it("does not render raw HTML from model output", () => {
    // XSS guard: react-markdown must not pass through raw HTML without rehype-raw.
    const { container } = render(
      <MessageBubble sender="CodePilot AI" text={'<img src=x onerror="alert(1)">'} />,
    );
    expect(container.querySelector("img")).toBeNull();
  });

  it("styles user messages distinctly", () => {
    const { container } = render(<MessageBubble sender="You" text="hi" />);
    expect(container.firstElementChild?.className).toContain("justify-end");
  });
});
