import { sidecarConnection } from "./api";
import { jobSchema, type Job } from "./schemas";

const DATA_PREFIX = "data: ";

export function parseFrames(buffer: string): { jobs: Job[]; rest: string } {
  const frames = buffer.split("\n\n");
  const rest = frames.pop() ?? "";
  const jobs: Job[] = [];
  for (const frame of frames) {
    const line = frame.split("\n").find((entry) => entry.startsWith(DATA_PREFIX));
    if (line) {
      const parsed = jobSchema.safeParse(JSON.parse(line.slice(DATA_PREFIX.length)));
      if (parsed.success) {
        jobs.push(parsed.data);
      }
    }
  }
  return { jobs, rest };
}

export async function streamJobs(onJob: (job: Job) => void, signal: AbortSignal): Promise<void> {
  const { baseUrl, token } = await sidecarConnection();
  const response = await fetch(`${baseUrl}/ingest/events`, {
    headers: { Authorization: `Bearer ${token}` },
    signal,
  });
  if (!response.ok || !response.body) {
    throw new Error("Event stream unavailable");
  }
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  for (;;) {
    const { done, value } = await reader.read();
    if (done) {
      return;
    }
    const parsed = parseFrames(buffer + value);
    buffer = parsed.rest;
    parsed.jobs.forEach(onJob);
  }
}
