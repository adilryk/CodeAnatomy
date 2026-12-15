import { readSSE, SSEParser } from "./sse";

describe("SSEParser", () => {
  it("parses events split across arbitrary chunk boundaries", () => {
    const p = new SSEParser();
    const raw = 'event: token\ndata: {"text":"Hel"}\n\nevent: token\ndata: {"text":"lo"}\n\n: heartbeat\n\nevent: done\ndata: {"ok":true}\n\n';
    const events = [];
    for (let i = 0; i < raw.length; i += 3) events.push(...p.push(raw.slice(i, i + 3)));
    expect(events).toEqual([
      { event: "token", data: '{"text":"Hel"}' },
      { event: "token", data: '{"text":"lo"}' },
      { event: "done", data: '{"ok":true}' },
    ]);
  });

  it("handles CRLF, multi-line data and default event names", () => {
    const p = new SSEParser();
    expect(p.push("data: a\r\ndata: b\r\n\r\n")).toEqual([{ event: "message", data: "a\nb" }]);
  });

  it("reads a ReadableStream", async () => {
    const enc = new TextEncoder();
    const body = new ReadableStream<Uint8Array>({
      start(c) {
        c.enqueue(enc.encode("event: meta\ndata: {}\n"));
        c.enqueue(enc.encode("\nevent: done\ndata: {}"));
        c.close();
      },
    });
    const out = [];
    for await (const ev of readSSE(body)) out.push(ev.event);
    expect(out).toEqual(["meta", "done"]);
  });
});
