import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { streamMessage } from "./conversations";
import { tokenStore } from "../lib/tokenStore";
import type { StreamEvent } from "./conversations";

function sseResponse(body: string, status = 200): Response {
  const encoder = new TextEncoder();
  const stream = new ReadableStream<Uint8Array>({
    start(controller) {
      controller.enqueue(encoder.encode(body));
      controller.close();
    },
  });
  return new Response(stream, {
    status,
    headers: { "Content-Type": "text/event-stream" },
  });
}

async function collect(gen: AsyncGenerator<StreamEvent>): Promise<StreamEvent[]> {
  const events: StreamEvent[] = [];
  for await (const event of gen) events.push(event);
  return events;
}

describe("streamMessage", () => {
  beforeEach(() => {
    tokenStore.setSession("access-token", "refresh-token");
  });

  afterEach(() => {
    tokenStore.clear();
    vi.restoreAllMocks();
  });

  it("maps SSE frames to typed events", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      sseResponse(
        'event: meta\ndata: {"model":"m","history_truncated":false,"context_files":["a.py"]}\n\n' +
          'event: delta\ndata: {"text":"Hello"}\n\n' +
          'event: delta\ndata: {"text":" world"}\n\n' +
          'event: usage\ndata: {"prompt_tokens":5,"completion_tokens":2,"total_tokens":7,"estimated":false}\n\n' +
          'event: done\ndata: {"message_id":"abc","finish_reason":"stop","cancelled":false}\n\n',
      ),
    );

    const events = await collect(streamMessage("conv-1", { content: "hi" }, new AbortController().signal));

    expect(events[0]).toEqual({
      type: "meta",
      model: "m",
      historyTruncated: false,
      contextFiles: ["a.py"],
    });
    const text = events
      .filter((event): event is Extract<StreamEvent, { type: "delta" }> => event.type === "delta")
      .map((event) => event.text)
      .join("");
    expect(text).toBe("Hello world");
    expect(events.at(-1)).toEqual({
      type: "done",
      messageId: "abc",
      finishReason: "stop",
      cancelled: false,
    });
  });

  it("sends the bearer token and the prompt in the body", async () => {
    const fetchSpy = vi
      .spyOn(globalThis, "fetch")
      .mockResolvedValue(sseResponse("event: done\ndata: {}\n\n"));

    await collect(streamMessage("conv-1", { content: "explain this", task: "explain" }, new AbortController().signal));

    const [url, init] = fetchSpy.mock.calls[0];
    expect(String(url)).toContain("/api/v1/conversations/conv-1/messages/stream");
    const headers = init?.headers as Record<string, string>;
    expect(headers.Authorization).toBe("Bearer access-token");
    expect(JSON.parse(String(init?.body))).toMatchObject({
      content: "explain this",
      task: "explain",
    });
  });

  it("surfaces an error event from the server", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      sseResponse('event: error\ndata: {"code":"provider_error","message":"Upstream failed."}\n\n'),
    );
    const events = await collect(streamMessage("conv-1", { content: "hi" }, new AbortController().signal));
    expect(events[0]).toEqual({
      type: "error",
      code: "provider_error",
      message: "Upstream failed.",
    });
  });

  it("throws a normalized error for a non-200 response", async () => {
    vi.spyOn(globalThis, "fetch").mockResolvedValue(
      new Response(
        JSON.stringify({ error: { code: "rate_limited", message: "Slow down." } }),
        { status: 429, headers: { "Content-Type": "application/json" } },
      ),
    );

    await expect(
      collect(streamMessage("conv-1", { content: "hi" }, new AbortController().signal)),
    ).rejects.toThrow("Slow down.");
  });
});
