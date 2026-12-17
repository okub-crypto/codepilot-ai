import client from "./client";
import type { MessageResponse, TokenPair, User } from "../types/api";

export const authApi = {
  async register(payload: { email: string; password: string; full_name: string }): Promise<User> {
    const { data } = await client.post<User>("/api/v1/auth/register", payload);
    return data;
  },

  async login(payload: { email: string; password: string }): Promise<TokenPair> {
    const { data } = await client.post<TokenPair>("/api/v1/auth/login", payload);
    return data;
  },

  async logout(refreshToken: string): Promise<void> {
    await client.post("/api/v1/auth/logout", { refresh_token: refreshToken });
  },

  async me(): Promise<User> {
    const { data } = await client.get<User>("/api/v1/auth/me");
    return data;
  },

  async updateProfile(payload: { full_name: string }): Promise<User> {
    const { data } = await client.patch<User>("/api/v1/auth/me", payload);
    return data;
  },

  async changePassword(payload: {
    current_password: string;
    new_password: string;
  }): Promise<MessageResponse> {
    const { data } = await client.post<MessageResponse>(
      "/api/v1/auth/change-password",
      payload,
    );
    return data;
  },

  async verifyEmail(token: string): Promise<MessageResponse> {
    const { data } = await client.post<MessageResponse>("/api/v1/auth/verify-email", { token });
    return data;
  },

  async resendVerification(email: string): Promise<MessageResponse> {
    const { data } = await client.post<MessageResponse>("/api/v1/auth/resend-verification", {
      email,
    });
    return data;
  },

  async forgotPassword(email: string): Promise<MessageResponse> {
    const { data } = await client.post<MessageResponse>("/api/v1/auth/forgot-password", {
      email,
    });
    return data;
  },

  async resetPassword(token: string, newPassword: string): Promise<MessageResponse> {
    const { data } = await client.post<MessageResponse>("/api/v1/auth/reset-password", {
      token,
      new_password: newPassword,
    });
    return data;
  },
};
