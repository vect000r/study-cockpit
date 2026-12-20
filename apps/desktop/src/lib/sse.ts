import { ApiError, sidecarConnection } from "./api";
import { chatEventSchema, type ChatEvent } from "./schemas";

export interface ChatBody {
  course: string | null;
  search_everything: boolean;
  message: string;
  chat_id: string | null;
}

export function parseChatFrames(buffer: string): { events: ChatEvent[]; rest: string } {
  const frames = buffer.replaceAll("\r\n", "\n").split("\n\n");
  const rest = frames.pop() ?? "";
  const events: ChatEvent[] = [];
  for (const frame of frames) {
    const lines = frame.split("\n");
    const name = lines.find((line) => line.startsWith("event:"))?.slice(6).trim();
    const data = lines
      .filter((line) => line.startsWith("data:"))
      .map((line) => line.slice(5).replace(/^ /, ""))
      .join("\n");
    if (name && data) {
      try {
        const parsed = chatEventSchema.safeParse({ event: name, data: JSON.parse(data) });
        if (parsed.success) {
          events.push(parsed.data);
        }
      } catch {
        continue;
      }
    }
  }
  return { events, rest };
}

async function detail(response: Response): Promise<string> {
  try {
    const body = (await response.json()) as { detail?: unknown };
    return typeof body.detail === "string" ? body.detail : "error";
  } catch {
    return "error";
  }
}

export async function streamChat(
  body: ChatBody,
  onEvent: (event: ChatEvent) => void,
  signal: AbortSignal,
): Promise<void> {
  const { baseUrl, token } = await sidecarConnection();
  const response = await fetch(`${baseUrl}/chat`, {
    method: "POST",
    headers: { Authorization: `Bearer ${token}`, "Content-Type": "application/json" },
    body: JSON.stringify(body),
    signal,
  });
  if (!response.ok || !response.body) {
    throw new ApiError(response.status, await detail(response));
  }
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  for (;;) {
    const { done, value } = await reader.read();
    if (done) {
      parseChatFrames(`${buffer}\n\n`).events.forEach(onEvent);
      return;
    }
    const parsed = parseChatFrames(buffer + value);
    buffer = parsed.rest;
    parsed.events.forEach(onEvent);
  }
}
