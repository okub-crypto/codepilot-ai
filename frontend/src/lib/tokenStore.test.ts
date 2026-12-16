import { beforeEach, describe, expect, it } from "vitest";

import { tokenStore } from "./tokenStore";

describe("tokenStore", () => {
  beforeEach(() => {
    tokenStore.clear();
  });

  it("stores and returns the access token", () => {
    tokenStore.setAccess("access-123");
    expect(tokenStore.getAccess()).toBe("access-123");
  });

  it("stores the refresh token in localStorage", () => {
    tokenStore.setRefresh("refresh-456");
    expect(tokenStore.getRefresh()).toBe("refresh-456");
    expect(localStorage.getItem("codepilot.refresh_token")).toBe("refresh-456");
  });

  it("keeps the access token out of localStorage", () => {
    tokenStore.setSession("access-abc", "refresh-abc");
    expect(localStorage.getItem("codepilot.access_token")).toBeNull();
  });

  it("reports whether a session exists", () => {
    expect(tokenStore.hasSession()).toBe(false);
    tokenStore.setSession("a", "b");
    expect(tokenStore.hasSession()).toBe(true);
  });

  it("clears everything", () => {
    tokenStore.setSession("a", "b");
    tokenStore.clear();
    expect(tokenStore.getAccess()).toBeNull();
    expect(tokenStore.getRefresh()).toBeNull();
    expect(tokenStore.hasSession()).toBe(false);
  });
});
