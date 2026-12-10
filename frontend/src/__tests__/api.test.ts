import { afterEach, describe, expect, it, vi } from "vitest";
import { api, auth, ApiError } from "../api";

afterEach(() => { vi.restoreAllMocks(); auth.set(null); });
const reply = (status: number, body: any) => Promise.resolve(new Response(JSON.stringify(body), { status, headers: { "Content-Type": "application/json" } }));

describe("api client", () => {
  it("sends the bearer token when signed in", async () => {
    const f = vi.spyOn(globalThis, "fetch").mockImplementation(() => reply(200, []));
    auth.set("tok-123"); await api.cases();
    const headers = f.mock.calls[0][1]!.headers as Headers;
    expect(headers.get("Authorization")).toBe("Bearer tok-123");
  });
  it("clears the session and notifies on 401", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(() => reply(401, { detail: "Session expired" }));
    const cb = vi.fn(); auth.onUnauthorized(cb); auth.set("old");
    await expect(api.cases()).rejects.toThrow("Session expired");
    expect(auth.get()).toBeNull(); expect(cb).toHaveBeenCalled();
  });
  it("a failed login does not trigger the global sign-out handler", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(() => reply(401, { detail: "Incorrect e-mail or password." }));
    const cb = vi.fn(); auth.onUnauthorized(cb);
    await expect(api.login("a@b.co", "x")).rejects.toBeInstanceOf(ApiError); expect(cb).not.toHaveBeenCalled();
  });
  it("formats validation errors", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(() => reply(422, { detail: [{ loc: ["body", "title"], msg: "too short" }] }));
    await expect(api.createCase({})).rejects.toThrow("title: too short");
  });
  it("reports an unreachable backend clearly", async () => {
    vi.spyOn(globalThis, "fetch").mockImplementation(() => Promise.reject(new TypeError("network")));
    await expect(api.health()).rejects.toThrow(/Cannot reach the ResolveAI API/);
  });
});
