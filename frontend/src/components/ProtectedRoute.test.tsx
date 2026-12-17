import { render, screen } from "@testing-library/react";
import { AxiosError } from "axios";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("../api/auth", () => ({
  authApi: {
    me: vi.fn(),
    login: vi.fn(),
    logout: vi.fn(),
    register: vi.fn(),
  },
}));

import { authApi } from "../api/auth";
import { AuthProvider } from "../context/AuthContext";
import { tokenStore } from "../lib/tokenStore";
import ProtectedRoute from "./ProtectedRoute";

const mockedMe = vi.mocked(authApi.me);

function unauthorized(): AxiosError {
  return new AxiosError("unauthorized", "ERR_BAD_REQUEST", undefined, undefined, {
    data: { error: { code: "unauthorized", message: "Authentication required." } },
    status: 401,
    statusText: "Unauthorized",
    headers: {},
    config: {},
  } as never);
}

function renderAt(path: string) {
  return render(
    <MemoryRouter initialEntries={[path]}>
      <AuthProvider>
        <Routes>
          <Route element={<ProtectedRoute />}>
            <Route path="/dashboard" element={<div>Dashboard content</div>} />
          </Route>
          <Route path="/login" element={<div>Login screen</div>} />
        </Routes>
      </AuthProvider>
    </MemoryRouter>,
  );
}

describe("ProtectedRoute", () => {
  beforeEach(() => {
    mockedMe.mockReset();
  });

  it("redirects anonymous visitors to the login page", async () => {
    renderAt("/dashboard");
    expect(await screen.findByText("Login screen")).toBeInTheDocument();
    expect(screen.queryByText("Dashboard content")).not.toBeInTheDocument();
  });

  it("renders protected content for an authenticated user", async () => {
    tokenStore.setSession("access", "refresh");
    mockedMe.mockResolvedValue({
      id: "1",
      email: "ada@example.com",
      full_name: "Ada",
      plan: "free",
      is_verified: true,
      created_at: new Date().toISOString(),
    });

    renderAt("/dashboard");
    expect(await screen.findByText("Dashboard content")).toBeInTheDocument();
  });

  it("signs the user out when the stored session is rejected", async () => {
    tokenStore.setSession("stale", "stale-refresh");
    mockedMe.mockRejectedValue(unauthorized());

    renderAt("/dashboard");
    expect(await screen.findByText("Login screen")).toBeInTheDocument();
    expect(tokenStore.hasSession()).toBe(false);
  });
});
