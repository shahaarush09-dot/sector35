import { beforeEach, describe, expect, test, vi } from "vitest";
import { alpacaSource, openStream, testKey, type Creds } from "./alpaca.ts";
import { clearKey, loadKey, saveKey } from "./key-store.ts";
import { ownerSource } from "./owner.ts";
import { tagOf, type Quote } from "./types.ts";

const CREDS: Creds = { id: "test-id", secret: "test-secret" };
const NOW = Date.UTC(2026, 11, 23, 15, 0, 0);
const ago = (seconds: number) => new Date(NOW - seconds * 1000).toISOString();
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });

describe("price tag", () => {
  const trade = (at: string): Quote => ({ symbol: "LLY", price: 1, at, from: "iex" });

  test("a trade in the last 60 seconds is live", () => {
    expect(tagOf(trade(ago(60)), NOW)).toBe("LIVE · IEX");
  });

  test("last trade over 60 seconds old is not tagged LIVE", () => {
    expect(tagOf(trade(ago(61)), NOW)).toBe("LAST TRADE · IEX");
  });

  test("the same quote stops being live as time passes, with no new data", () => {
    const quote = trade(ago(55));
    expect(tagOf(quote, NOW)).toBe("LIVE · IEX");
    expect(tagOf(quote, NOW + 6_000)).toBe("LAST TRADE · IEX");
  });

  test("a trade stamped well in the future, from a wrong clock, is not live", () => {
    expect(tagOf(trade(ago(-120)), NOW)).toBe("LAST TRADE · IEX");
  });

  test("a close is always a close", () => {
    expect(tagOf({ ...trade(ago(1)), from: "close" }, NOW)).toBe("CLOSE");
  });
});

describe("Alpaca quotes", () => {
  const source = (fetcher: typeof fetch) => alpacaSource(CREDS, fetcher);

  test("market closed shows the last trade and its own time", async () => {
    const at = ago(16 * 3600);
    const [quote] = await source(async () => json({ LLY: { latestTrade: { p: 10.5, t: at } } })).quote(["LLY"]);
    expect(quote).toEqual({ symbol: "LLY", price: 10.5, at, from: "iex" });
  });

  test("symbol with no IEX trade returns NoQuote with a reason, in the order asked", async () => {
    const quotes = await source(async () => json({ LLY: { latestTrade: { p: 1, t: ago(1) } }, CVM: null })).quote(["RHHBY", "LLY", "CVM"]);
    expect(quotes.map((q) => q.symbol)).toEqual(["RHHBY", "LLY", "CVM"]);
    expect(quotes[0]).toEqual({ symbol: "RHHBY", reason: "No IEX trade for this symbol" });
    expect(quotes[2]).toHaveProperty("reason");
  });

  test.each([0, -1, null, "12"])("a price of %j is refused, not shown", async (p) => {
    const [quote] = await source(async () => json({ LLY: { latestTrade: { p, t: ago(1) } } })).quote(["LLY"]);
    expect(quote).toHaveProperty("reason");
  });

  test("the key travels in headers, never in the address", async () => {
    const fetcher = vi.fn<typeof fetch>(async () => json({}));
    await source(fetcher).quote(["LLY"]);
    const [url, init] = fetcher.mock.calls[0]!;
    expect(String(url)).toMatch(/^https:\/\/data\.alpaca\.markets\//);
    expect(String(url)).not.toContain(CREDS.secret);
    expect(new Headers(init?.headers).get("APCA-API-SECRET-KEY")).toBe(CREDS.secret);
  });

  test("a request that hangs is given up on", async () => {
    const fetcher = vi.fn<typeof fetch>(async () => json({}));
    await source(fetcher).quote(["LLY"]);
    expect(fetcher.mock.calls[0]![1]?.signal).toBeInstanceOf(AbortSignal);
  });

  test("hitting the rate limit gives a reason for every symbol", async () => {
    const quotes = await source(async () => json({}, 429)).quote(["LLY", "CVM"]);
    expect(quotes).toEqual(["LLY", "CVM"].map((symbol) => ({ symbol, reason: "Alpaca's limit was reached. Try again in a minute" })));
  });
});

describe("key check", () => {
  test("rejected key and network failure give different answers", async () => {
    expect(await testKey(CREDS, async () => json({}, 200))).toBe("ok");
    expect(await testKey(CREDS, async () => json({}, 401))).toBe("rejected");
    expect(await testKey(CREDS, async () => json({}, 403))).toBe("rejected");
    expect(await testKey(CREDS, async () => json({}, 500))).toBe("unreachable");
    expect(await testKey(CREDS, async () => Promise.reject(new TypeError("offline")))).toBe("unreachable");
  });
});

class FakeSocket {
  static last: FakeSocket;
  sent: string[] = [];
  closed = false;
  onopen: (() => void) | null = null;
  onmessage: ((e: { data: string }) => void) | null = null;
  onclose: (() => void) | null = null;
  constructor() { FakeSocket.last = this; }
  send(data: string) { this.sent.push(data); }
  close() { this.closed = true; this.onclose?.(); }
  say(...messages: object[]) { this.onmessage?.({ data: JSON.stringify(messages) }); }
}

describe("live stream", () => {
  const start = (symbols = ["LLY"]) => {
    const onTrade = vi.fn(), onState = vi.fn();
    const close = openStream(CREDS, symbols, { onTrade, onState }, FakeSocket as unknown as typeof WebSocket);
    return { onTrade, onState, close, socket: FakeSocket.last };
  };

  test("signs in, subscribes, then passes on trades", () => {
    const { socket, onTrade, onState } = start();
    socket.say({ T: "success", msg: "connected" });
    socket.say({ T: "success", msg: "authenticated" });
    expect(JSON.parse(socket.sent[1]!)).toEqual({ action: "subscribe", trades: ["LLY"] });
    socket.say({ T: "t", S: "LLY", p: 11, t: ago(1) }, { T: "q", S: "LLY" });
    expect(onTrade.mock.calls).toEqual([[{ symbol: "LLY", price: 11, at: ago(1), from: "iex" }]]);
    expect(onState).toHaveBeenCalledWith("live");
  });

  test("never asks for more than the 30 symbols the free plan allows", () => {
    const { socket } = start(Array.from({ length: 50 }, (_, i) => `S${i}`));
    socket.say({ T: "success", msg: "authenticated" });
    expect(JSON.parse(socket.sent.at(-1)!).trades).toHaveLength(30);
  });

  test("a refusal stays on screen when Alpaca then hangs up", () => {
    const { socket, onState } = start();
    socket.say({ T: "error", code: 406, msg: "connection limit exceeded" });
    socket.close();
    expect(onState).toHaveBeenLastCalledWith("refused");
  });

  test("a dropped connection is reported", () => {
    const { socket, onState } = start();
    socket.close();
    expect(onState).toHaveBeenLastCalledWith("dropped");
  });

  test("a dropped connection is opened again, waiting longer each time", () => {
    vi.useFakeTimers();
    const { socket, onState, close } = start();
    socket.close();
    vi.advanceTimersByTime(1_999);
    expect(FakeSocket.last).toBe(socket);
    vi.advanceTimersByTime(1);
    const second = FakeSocket.last;
    expect(second).not.toBe(socket);
    second.close();
    vi.advanceTimersByTime(3_999);
    expect(FakeSocket.last).toBe(second);
    vi.advanceTimersByTime(1);
    const third = FakeSocket.last;
    third.say({ T: "success", msg: "connected" }, { T: "success", msg: "authenticated" });
    expect(JSON.parse(third.sent[0]!).action).toBe("auth");
    expect(onState).toHaveBeenLastCalledWith("live");
    third.close();
    vi.advanceTimersByTime(2_000);
    expect(FakeSocket.last).not.toBe(third);
    close();
    vi.useRealTimers();
  });

  test("a refusal or closing on purpose never reconnects", () => {
    vi.useFakeTimers();
    const refused = start();
    refused.socket.say({ T: "error", code: 406, msg: "connection limit exceeded" });
    refused.socket.close();
    vi.advanceTimersByTime(600_000);
    expect(FakeSocket.last).toBe(refused.socket);
    const dropped = start();
    dropped.socket.close();
    dropped.close();
    vi.advanceTimersByTime(600_000);
    expect(FakeSocket.last).toBe(dropped.socket);
    vi.useRealTimers();
  });

  test("closing on purpose stops everything quietly", () => {
    const { socket, onTrade, onState, close } = start();
    close();
    expect(socket.closed).toBe(true);
    socket.say({ T: "t", S: "LLY", p: 11, t: ago(1) });
    expect(onTrade).not.toHaveBeenCalled();
    expect(onState).not.toHaveBeenCalledWith("dropped");
  });
});

describe("key storage", () => {
  const box = new Map<string, string>();
  beforeEach(() => {
    box.clear();
    vi.stubGlobal("sessionStorage", {
      getItem: (k: string) => box.get(k) ?? null,
      setItem: (k: string, v: string) => void box.set(k, v),
      removeItem: (k: string) => void box.delete(k),
    });
  });

  test("forget my key clears storage", () => {
    saveKey({ id: " test-id ", secret: "test-secret\n" });
    expect(loadKey()).toEqual(CREDS);
    clearKey();
    expect(loadKey()).toBeNull();
    expect(box.size).toBe(0);
  });

  test("damaged storage counts as no key", () => {
    sessionStorage.setItem("s35.alpaca", "{oops");
    expect(loadKey()).toBeNull();
  });
});

describe("owner closes", () => {
  const file = { date: "2026-12-22", closed_at: "2026-12-22T21:00:00Z", source: "Massive", closes: { LLY: 10.5 } };

  test("shows the close with its session time, and a reason when missing", async () => {
    const quotes = await ownerSource(async () => json(file)).quote(["LLY", "ZZZZQ"]);
    expect(quotes[0]).toEqual({ symbol: "LLY", price: 10.5, at: file.closed_at, from: "close" });
    expect(quotes[1]).toEqual({ symbol: "ZZZZQ", reason: "No close stored for 2026-12-22" });
  });

  test("logged out and not pulled yet are told apart", async () => {
    const reason = async (status: number) =>
      (await ownerSource(async () => new Response(null, { status })).quote(["LLY"]))[0];
    expect(await reason(401)).toEqual({ symbol: "LLY", reason: "Log in to see closing prices" });
    expect(await reason(404)).toEqual({ symbol: "LLY", reason: "No closing prices yet. Run: npm run data:pull" });
  });
});
