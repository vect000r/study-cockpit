import { afterEach, describe, expect, it, vi } from "vitest";
import { z } from "zod";

import { ApiError, createApi } from "./api";

const connection = () => Promise.resolve({ baseUrl: "http://127.0.0.1:5000", token: "secret" });
const schema = z.object({ name: z.string() });

function respond(body: unknown, status = 200) {
  const fetchMock = vi.fn().mockResolvedValue(
    new Response(JSON.stringify(body), {
      status,
      headers: { "Content-Type": "application/json" },
    }),
  );
  vi.stubGlobal("fetch", fetchMock);
  return fetchMock;
}

afterEach(() => {
  vi.unstubAllGlobals();
});

describe("api client", () => {
  it("adds the bearer header and base url to a get", async () => {
    const fetchMock = respond({ name: "ok" });
    const result = await createApi({ connection }).get("/health", schema);
    const [url, init] = fetchMock.mock.calls[0];
    expect(result).toEqual({ name: "ok" });
    expect(url).toBe("http://127.0.0.1:5000/health");
    expect(init.method).toBe("GET");
    expect(init.headers.Authorization).toBe("Bearer secret");
  });

  it("sends a json body on post", async () => {
    const fetchMock = respond({ name: "made" });
    await createApi({ connection }).post("/courses", { name: "made" }, schema);
    const [, init] = fetchMock.mock.calls[0];
    expect(init.method).toBe("POST");
    expect(init.headers["Content-Type"]).toBe("application/json");
    expect(init.body).toBe('{"name":"made"}');
  });

  it("sends a json body on put", async () => {
    const fetchMock = respond({ name: "kept" });
    await createApi({ connection }).put("/config", { name: "kept" }, schema);
    expect(fetchMock.mock.calls[0][1].method).toBe("PUT");
  });

  it("sends a json body on patch", async () => {
    const fetchMock = respond({ name: "patched" });
    await createApi({ connection }).patch("/deadlines/1", { name: "patched" }, schema);
    const [, init] = fetchMock.mock.calls[0];
    expect(init.method).toBe("PATCH");
    expect(init.body).toBe('{"name":"patched"}');
  });

  it("resolves a 204 through the schema without reading json", async () => {
    const json = vi.fn();
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue({ ok: true, status: 204, json }));
    const result = await createApi({ connection }).delete("/deadlines/1", z.void());
    expect(result).toBeUndefined();
    expect(json).not.toHaveBeenCalled();
  });

  it("maps an error response to an ApiError with status and code", async () => {
    respond({ detail: "Course already exists" }, 409);
    const failure = createApi({ connection }).get("/courses", schema);
    await expect(failure).rejects.toMatchObject({
      name: "ApiError",
      status: 409,
      code: "Course already exists",
    });
    await expect(failure).rejects.toBeInstanceOf(ApiError);
  });

  it("reads the code from an error object body", async () => {
    respond({ error: { code: "bad_model_output" } }, 502);
    await expect(createApi({ connection }).get("/x", schema)).rejects.toMatchObject({
      status: 502,
      code: "bad_model_output",
    });
  });

  it("falls back to a generic code when the error body is not json", async () => {
    vi.stubGlobal("fetch", vi.fn().mockResolvedValue(new Response("boom", { status: 500 })));
    await expect(createApi({ connection }).get("/x", schema)).rejects.toMatchObject({
      status: 500,
      code: "error",
    });
  });

  it("rejects when the response does not match the schema", async () => {
    respond({ name: 5 });
    await expect(createApi({ connection }).get("/x", schema)).rejects.toBeInstanceOf(z.ZodError);
  });

  it("maps a network failure to an ApiError", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new TypeError("down")));
    await expect(createApi({ connection }).get("/x", schema)).rejects.toMatchObject({
      status: 0,
      code: "network",
    });
  });

  it("maps a timeout to an ApiError with the timeout code", async () => {
    vi.stubGlobal("fetch", vi.fn().mockRejectedValue(new DOMException("late", "TimeoutError")));
    await expect(createApi({ connection }).get("/x", schema)).rejects.toMatchObject({
      status: 0,
      code: "timeout",
    });
  });

  it("passes an abort signal to fetch", async () => {
    const fetchMock = respond({ name: "ok" });
    await createApi({ connection, timeoutMs: 1000 }).get("/x", schema);
    expect(fetchMock.mock.calls[0][1].signal).toBeInstanceOf(AbortSignal);
  });
});
