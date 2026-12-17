import { renderHook, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("../api/client", () => ({
  default: { get: vi.fn() },
}));

import client from "../api/client";
import { useAiAvailability } from "./useAiAvailability";

const mockedGet = vi.mocked(client.get);

describe("useAiAvailability", () => {
  beforeEach(() => {
    mockedGet.mockReset();
  });

  it("reports an unconfigured provider", async () => {
    mockedGet.mockResolvedValue({
      data: { llm_provider: "groq", llm_configured: false },
    } as never);

    const { result } = renderHook(() => useAiAvailability());

    await waitFor(() => expect(result.current.configured).toBe(false));
    expect(result.current.provider).toBe("groq");
    expect(mockedGet).toHaveBeenCalledWith("/api/v1/readyz");
  });

  it("reports a configured provider", async () => {
    mockedGet.mockResolvedValue({
      data: { llm_provider: "groq", llm_configured: true },
    } as never);

    const { result } = renderHook(() => useAiAvailability());

    await waitFor(() => expect(result.current.configured).toBe(true));
  });

  it("stays unknown when the probe fails", async () => {
    mockedGet.mockRejectedValue(new Error("offline"));

    const { result } = renderHook(() => useAiAvailability());

    await waitFor(() => expect(mockedGet).toHaveBeenCalled());
    expect(result.current.configured).toBeNull();
  });
});
