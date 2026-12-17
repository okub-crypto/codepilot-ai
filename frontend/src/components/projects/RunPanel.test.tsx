import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { AxiosError } from "axios";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("../../api/sandbox", () => ({
  default: { run: vi.fn(), runs: vi.fn() },
}));

import sandboxApi from "../../api/sandbox";
import type { ExecutionRun } from "../../types/api";
import RunPanel from "./RunPanel";

const mockedRun = vi.mocked(sandboxApi.run);

function axiosErrorWith(status: number, code: string): AxiosError {
  return new AxiosError("failed", undefined, undefined, undefined, {
    status,
    statusText: "Error",
    headers: {},
    config: { headers: {} },
    data: { error: { code, message: "nope" } },
  } as never);
}

function execution(overrides: Partial<ExecutionRun> = {}): ExecutionRun {
  return {
    id: "run-1",
    language: "python",
    status: "passed",
    exit_code: 0,
    stdout: "Hello, CodePilot!\n",
    stderr: "",
    duration_ms: 123,
    output_truncated: false,
    project_id: "p1",
    created_at: new Date().toISOString(),
    ...overrides,
  };
}

describe("RunPanel", () => {
  beforeEach(() => {
    mockedRun.mockReset();
  });

  it("sends the editor contents to the sandbox", async () => {
    mockedRun.mockResolvedValue(execution());
    const onError = vi.fn();
    render(<RunPanel projectId="p1" onError={onError} />);

    await userEvent.click(screen.getByRole("button", { name: /^Run$/ }));

    await waitFor(() => expect(mockedRun).toHaveBeenCalledTimes(1));
    const payload = mockedRun.mock.calls[0][0];
    expect(payload.language).toBe("python");
    expect(payload.project_id).toBe("p1");
    expect(Object.keys(payload.files)).toEqual(["main.py"]);
    expect(payload.files["main.py"]).toContain("def greet");
  });

  it("renders stdout and the exit status after a run", async () => {
    mockedRun.mockResolvedValue(execution());
    render(<RunPanel projectId="p1" onError={vi.fn()} />);

    await userEvent.click(screen.getByRole("button", { name: /^Run$/ }));

    expect(await screen.findByText(/passed/)).toBeInTheDocument();
    expect(screen.getByText(/Hello, CodePilot!/)).toBeInTheDocument();
  });

  it("explains when execution is disabled on the deployment", async () => {
    mockedRun.mockRejectedValue(axiosErrorWith(503, "sandbox_unavailable"));
    render(<RunPanel projectId="p1" onError={vi.fn()} />);

    await userEvent.click(screen.getByRole("button", { name: /^Run$/ }));

    expect(await screen.findByText(/Code execution is not enabled/)).toBeInTheDocument();
  });

  it("points at billing when the monthly run quota is spent", async () => {
    mockedRun.mockRejectedValue(axiosErrorWith(402, "quota_exceeded"));
    render(<RunPanel projectId="p1" onError={vi.fn()} />);

    await userEvent.click(screen.getByRole("button", { name: /^Run$/ }));

    expect(await screen.findByText(/used all sandbox runs/)).toBeInTheDocument();
  });

  it("switches the entry filename for bash", async () => {
    mockedRun.mockResolvedValue(execution({ language: "bash", stdout: "hi\n" }));
    render(<RunPanel projectId="p1" onError={vi.fn()} />);

    await userEvent.selectOptions(screen.getByLabelText("Language"), "bash");
    await userEvent.click(screen.getByRole("button", { name: /^Run$/ }));

    await waitFor(() => expect(mockedRun).toHaveBeenCalled());
    expect(Object.keys(mockedRun.mock.calls[0][0].files)).toEqual(["main.sh"]);
  });
});
