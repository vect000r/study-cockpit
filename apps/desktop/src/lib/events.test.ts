import { describe, expect, it } from "vitest";

import { parseFrames } from "./events";

const job = { id: "1", course: "c", file_name: "a.pdf", state: "done", error_code: null, doc_id: "d" };

describe("parseFrames", () => {
  it("returns whole frames and keeps the partial rest", () => {
    const frame = `event: job\ndata: ${JSON.stringify(job)}\n\n`;
    const parsed = parseFrames(`${frame}: keepalive\n\n${frame}event: jo`);
    expect(parsed.jobs).toHaveLength(2);
    expect(parsed.rest).toBe("event: jo");
  });
});
