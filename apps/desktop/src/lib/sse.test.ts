import { describe, expect, it } from "vitest";

import { parseChatFrames } from "./sse";

const progress = 'event: progress\ndata: {"kind":"drafting"}\n\n';
const failure = 'event: error\ndata: {"code":"usage_limit"}\n\n';

describe("parseChatFrames", () => {
  it("parses complete frames and keeps the partial tail", () => {
    const { events, rest } = parseChatFrames(progress + failure + "event: progress\ndata: {");
    expect(events.map((event) => event.event)).toEqual(["progress", "error"]);
    expect(rest).toBe("event: progress\ndata: {");
  });

  it("completes a frame split across chunks", () => {
    const first = parseChatFrames(progress.slice(0, 20));
    expect(first.events).toEqual([]);
    const second = parseChatFrames(first.rest + progress.slice(20));
    expect(second.events).toEqual([{ event: "progress", data: { kind: "drafting" } }]);
  });

  it("joins multi-line data and handles CRLF", () => {
    const frame = 'event: error\r\ndata: {"code":\r\ndata: "timeout"}\r\n\r\n';
    expect(parseChatFrames(frame).events).toEqual([{ event: "error", data: { code: "timeout" } }]);
  });

  it("skips unknown events", () => {
    expect(parseChatFrames('event: other\ndata: {"a":1}\n\n').events).toEqual([]);
  });

  it("skips a frame with broken json", () => {
    expect(parseChatFrames("event: error\ndata: {oops\n\n" + failure).events).toHaveLength(1);
  });
});
