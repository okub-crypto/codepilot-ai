import { render, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { AxiosError } from "axios";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("../../api/auth", () => ({
  authApi: {
    me: vi.fn(),
    login: vi.fn(),
    logout: vi.fn(),
    register: vi.fn(),
  },
}));

import { authApi } from "../../api/auth";
import { AuthProvider } from "../../context/AuthContext";
import LoginPage from "./LoginPage";

const mockedLogin = vi.mocked(authApi.login);

function renderLogin() {
  return render(
    <MemoryRouter initialEntries={["/login"]}>
      <AuthProvider>
        <Routes>
          <Route path="/login" element={<LoginPage />} />
          <Route path="/dashboard" element={<div>Dashboard content</div>} />
        </Routes>
      </AuthProvider>
    </MemoryRouter>,
  );
}

describe("LoginPage", () => {
  beforeEach(() => {
    mockedLogin.mockReset();
    vi.mocked(authApi.me).mockReset();
  });

  it("labels its inputs for assistive technology", () => {
    renderLogin();
    expect(screen.getByLabelText("Email")).toBeInTheDocument();
    expect(screen.getByLabelText("Password")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Sign in" })).toBeInTheDocument();
  });

  it("shows the server's error message when credentials are rejected", async () => {
    mockedLogin.mockRejectedValue(
      new AxiosError("unauthorized", "ERR_BAD_REQUEST", undefined, undefined, {
        data: { error: { code: "unauthorized", message: "Incorrect email or password." } },
        status: 401,
        statusText: "Unauthorized",
        headers: {},
        config: {},
      } as never),
    );

    renderLogin();
    await userEvent.type(screen.getByLabelText("Email"), "ada@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "Wrong-Password-1");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));

    expect(await screen.findByRole("alert")).toHaveTextContent(
      "Incorrect email or password.",
    );
  });

  it("navigates to the dashboard on success", async () => {
    mockedLogin.mockResolvedValue({
      access_token: "a",
      refresh_token: "b",
      token_type: "bearer",
      expires_in: 1800,
      user: {
        id: "1",
        email: "ada@example.com",
        full_name: "Ada",
        plan: "free",
        is_verified: true,
        created_at: new Date().toISOString(),
      },
    });

    renderLogin();
    await userEvent.type(screen.getByLabelText("Email"), "ada@example.com");
    await userEvent.type(screen.getByLabelText("Password"), "Str0ng-Passphrase-42");
    await userEvent.click(screen.getByRole("button", { name: "Sign in" }));

    await waitFor(() => expect(screen.getByText("Dashboard content")).toBeInTheDocument());
  });
});
