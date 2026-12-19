import { afterEach, describe, expect, it, vi } from "vitest";
import { api, ApiError, errorMessage } from "./api";

afterEach(() => {
  vi.restoreAllMocks();
  document.cookie = "pp_csrf=; expires=Thu, 01 Jan 1970 00:00:00 GMT";
});

function mockFetch(status: number, body: unknown) {
  return vi.spyOn(globalThis, "fetch").mockImplementation(async () =>
    new Response(JSON.stringify(body), { status, headers: { "content-type": "application/json" } }),
  );
}

describe("api client", () => {
  it("sends the CSRF cookie value as a header on unsafe methods only", async () => {
    document.cookie = "pp_csrf=tok123";
    const f = mockFetch(200, { ok: true });
    await api("/x", { method: "POST", body: { a: 1 } });
    await api("/y");
    const post = f.mock.calls[0][1]!;
    const get = f.mock.calls[1][1]!;
    expect(new Headers(post.headers).get("X-CSRF-Token")).toBe("tok123");
    expect(new Headers(get.headers).get("X-CSRF-Token")).toBeNull();
    expect(f.mock.calls[0][0]).toBe("/api/v1/x");
    expect(post.credentials).toBe("same-origin");
  });

  it("builds query strings and skips empty values", async () => {
    const f = mockFetch(200, {});
    await api("/challenges", { query: { skill: "sql", type: "", page: 2, q: undefined } });
    expect(f.mock.calls[0][0]).toBe("/api/v1/challenges?skill=sql&page=2");
  });

  it("turns the error envelope into an ApiError with a readable message", async () => {
    mockFetch(422, { error: { code: "validation_error", message: "Request validation failed", details: { errors: [{ loc: ["body", "email"], msg: "not a valid email" }] } } });
    const err = (await api("/auth/login", { method: "POST", body: {} }).catch((e: unknown) => e)) as ApiError;
    expect(err).toBeInstanceOf(ApiError);
    expect(err.status).toBe(422);
    expect(errorMessage(err)).toBe("email: not a valid email");
  });
});
