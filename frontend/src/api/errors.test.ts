import { AxiosError, type AxiosResponse } from "axios";
import { describe, expect, it } from "vitest";

import { firstFieldError, normalizeError } from "./errors";

function apiError(status: number, data: unknown): AxiosError {
  return new AxiosError("Request failed", "ERR_BAD_REQUEST", undefined, undefined, {
    data,
    status,
    statusText: "",
    headers: {},
    config: {},
  } as AxiosResponse);
}

describe("normalizeError", () => {
  it("uses the API error envelope when present", () => {
    const result = normalizeError(
      apiError(401, { error: { code: "unauthorized", message: "Incorrect email or password." } }),
    );
    expect(result.code).toBe("unauthorized");
    expect(result.message).toBe("Incorrect email or password.");
    expect(result.status).toBe(401);
  });

  it("falls back to a generic message for unexpected responses", () => {
    const result = normalizeError(apiError(500, "boom"));
    expect(result.code).toBe("http_error");
    expect(result.message).toContain("500");
  });

  it("reports network failures clearly", () => {
    const error = new AxiosError("Network Error", "ERR_NETWORK");
    expect(normalizeError(error).code).toBe("network_error");
  });

  it("reports timeouts distinctly", () => {
    const error = new AxiosError("timeout", "ECONNABORTED");
    expect(normalizeError(error).code).toBe("timeout");
  });

  it("handles non-axios throwables", () => {
    expect(normalizeError(new Error("boom")).message).toBe("boom");
    expect(normalizeError("nonsense").code).toBe("unknown_error");
  });
});

describe("firstFieldError", () => {
  it("returns the first validation message", () => {
    const error = normalizeError(
      apiError(422, {
        error: {
          code: "validation_error",
          message: "The request failed validation.",
          details: [{ loc: ["body", "password"], msg: "Too short", type: "value_error" }],
        },
      }),
    );
    expect(firstFieldError(error)).toBe("Too short");
  });

  it("returns null when there are no field details", () => {
    expect(firstFieldError({ code: "x", message: "y" })).toBeNull();
  });
});
