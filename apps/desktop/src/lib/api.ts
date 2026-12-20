import { z } from "zod";

import { getSidecarInfo } from "./sidecar";

export const DEFAULT_TIMEOUT_MS = 30_000;

export class ApiError extends Error {
  readonly status: number;
  readonly code: string;

  constructor(status: number, code: string) {
    super(`Request failed with status ${status} (${code})`);
    this.name = "ApiError";
    this.status = status;
    this.code = code;
  }
}

export interface Connection {
  baseUrl: string;
  token: string;
}

export interface ApiOptions {
  connection?: () => Promise<Connection>;
  timeoutMs?: number;
}

export async function sidecarConnection(): Promise<Connection> {
  const info = await getSidecarInfo();
  if (info.state !== "ready") {
    throw new ApiError(0, info.state);
  }
  return { baseUrl: `http://127.0.0.1:${info.port}`, token: info.token };
}

async function errorCode(response: Response): Promise<string> {
  try {
    const body: unknown = await response.json();
    const parsed = z
      .union([
        z.object({ detail: z.string() }).transform((value) => value.detail),
        z.object({ error: z.object({ code: z.string() }) }).transform((value) => value.error.code),
      ])
      .safeParse(body);
    return parsed.success ? parsed.data : "error";
  } catch {
    return "error";
  }
}

export function createApi(options: ApiOptions = {}) {
  const connect = options.connection ?? sidecarConnection;
  const timeoutMs = options.timeoutMs ?? DEFAULT_TIMEOUT_MS;

  async function request<T>(
    method: "GET" | "POST" | "PUT" | "PATCH" | "DELETE",
    path: string,
    schema: z.ZodType<T>,
    body?: unknown,
  ): Promise<T> {
    const { baseUrl, token } = await connect();
    const headers: Record<string, string> = { Authorization: `Bearer ${token}` };
    if (body !== undefined) {
      headers["Content-Type"] = "application/json";
    }
    let response: Response;
    try {
      response = await fetch(`${baseUrl}${path}`, {
        method,
        headers,
        body: body === undefined ? undefined : JSON.stringify(body),
        signal: AbortSignal.timeout(timeoutMs),
      });
    } catch (error) {
      const timedOut = error instanceof DOMException && error.name === "TimeoutError";
      throw new ApiError(0, timedOut ? "timeout" : "network");
    }
    if (!response.ok) {
      throw new ApiError(response.status, await errorCode(response));
    }
    if (response.status === 204) {
      return schema.parse(undefined);
    }
    return schema.parse(await response.json());
  }

  return {
    get: <T>(path: string, schema: z.ZodType<T>) => request("GET", path, schema),
    post: <T>(path: string, body: unknown, schema: z.ZodType<T>) =>
      request("POST", path, schema, body),
    put: <T>(path: string, body: unknown, schema: z.ZodType<T>) =>
      request("PUT", path, schema, body),
    patch: <T>(path: string, body: unknown, schema: z.ZodType<T>) =>
      request("PATCH", path, schema, body),
    delete: <T>(path: string, schema: z.ZodType<T>) => request("DELETE", path, schema),
  };
}

export const api = createApi();
