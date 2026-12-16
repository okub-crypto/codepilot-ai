import { describe, expect, it } from "vitest";

import { parseFrame, parseSseStream } from "./sse";

function streamOf(...chunks: string[]): ReadableStream<Uint8Array> {
  const encoder = new TextEncoder();
  return new ReadableStream({
    start(controller) {
      for (const chunk of chunks) controller.enqueue(encoder.encode(chunk));
      controller.close();
    },
  });
}

async function collect(stream: ReadableStream<Uint8Array>) {
  const frames = [];
  for await (const frame of parseSseStream(stream)) frames.push(frame);
  return frames;
}

describe("parseFrame", () => {
  it("reads an event name and JSON payload", () => {
    const frame = parseFrame('event: delta\ndata: {"text":"hi"}');
    expect(frame).toEqual({ event: "delta", data: { text: "hi" } });
  });

  it("defaults the event name to message", () => {
    expect(parseFrame('data: {"a":1}')?.event).toBe("message");
  });

  it("joins multiple data lines", () => {
    const frame = parseFrame("event: x\ndata: line1\ndata: line2");
    expect(frame?.data).toBe("line1\nline2");
  });

  it("ignores comment lines", () => {
    expect(parseFrame(": keep-alive\nevent: ping\ndata: {}")).toEqual({
      event: "ping",
      data: {},
    });
  });

  it("returns null when there is no data", () => {
    expect(parseFrame("event: only-name")).toBeNull();
    expect(parseFrame("")).toBeNull();
  });
});

describe("parseSseStream", () => {
  it("parses frames split across chunk boundaries", async () => {
    const frames = await collect(
      streamOf('event: delta\ndata: {"text":"a"}\n\n', 'event: delta\ndata: {"text":"b"}\n\n'),
    );
    expect(frames).toHaveLength(2);
    expect(frames[0].data).toEqual({ text: "a" });
    expect(frames[1].data).toEqual({ text: "b" });
  });

  it("handles a frame split mid-payload", async () => {
    const frames = await collect(
      streamOf('event: delta\ndata: {"te', 'xt":"hello"}\n\n'),
    );
    expect(frames).toHaveLength(1);
    expect(frames[0].data).toEqual({ text: "hello" });
  });

  it("emits a trailing frame with no blank line", async () => {
    const frames = await collect(streamOf('event: done\ndata: {"ok":true}'));
    expect(frames).toHaveLength(1);
    expect(frames[0].event).toBe("done");
  });

  it("returns nothing for an empty stream", async () => {
    expect(await collect(streamOf())).toEqual([]);
  });
});
