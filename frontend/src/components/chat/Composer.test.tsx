import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { describe, expect, it, vi } from "vitest";

import Composer from "./Composer";

describe("Composer", () => {
  it("sends the trimmed prompt on Enter", async () => {
    const onSend = vi.fn().mockResolvedValue(true);
    render(<Composer onSend={onSend} onCancel={vi.fn()} pending={false} />);

    await userEvent.type(screen.getByLabelText("Message CodePilot AI"), "hello{Enter}");

    expect(onSend).toHaveBeenCalledWith("hello", "chat");
  });

  it("inserts a newline on Shift+Enter instead of sending", async () => {
    const onSend = vi.fn().mockResolvedValue(true);
    render(<Composer onSend={onSend} onCancel={vi.fn()} pending={false} />);

    await userEvent.type(screen.getByLabelText("Message CodePilot AI"), "line one{Shift>}{Enter}{/Shift}line two");

    expect(onSend).not.toHaveBeenCalled();
  });

  it("passes the selected task mode", async () => {
    const onSend = vi.fn().mockResolvedValue(true);
    render(<Composer onSend={onSend} onCancel={vi.fn()} pending={false} />);

    await userEvent.selectOptions(screen.getByLabelText("Mode"), "debug");
    await userEvent.type(screen.getByLabelText("Message CodePilot AI"), "why fail?{Enter}");

    expect(onSend).toHaveBeenCalledWith("why fail?", "debug");
  });

  it("restores the draft when the send fails", async () => {
    const onSend = vi.fn().mockResolvedValue(false);
    render(<Composer onSend={onSend} onCancel={vi.fn()} pending={false} />);

    const textarea = screen.getByLabelText("Message CodePilot AI") as HTMLTextAreaElement;
    await userEvent.type(textarea, "important prompt{Enter}");

    await waitFor(() => expect(textarea.value).toBe("important prompt"));
  });

  it("clears the draft after a successful send", async () => {
    const onSend = vi.fn().mockResolvedValue(true);
    render(<Composer onSend={onSend} onCancel={vi.fn()} pending={false} />);

    const textarea = screen.getByLabelText("Message CodePilot AI") as HTMLTextAreaElement;
    await userEvent.type(textarea, "hello{Enter}");

    await waitFor(() => expect(textarea.value).toBe(""));
  });

  it("shows Stop while a reply is streaming", () => {
    render(<Composer onSend={vi.fn()} onCancel={vi.fn()} pending />);
    expect(screen.getByRole("button", { name: "Stop" })).toBeInTheDocument();
  });

  it("does not send blank input", async () => {
    const onSend = vi.fn().mockResolvedValue(true);
    render(<Composer onSend={onSend} onCancel={vi.fn()} pending={false} />);

    await userEvent.type(screen.getByLabelText("Message CodePilot AI"), "   {Enter}");

    expect(onSend).not.toHaveBeenCalled();
  });
});
