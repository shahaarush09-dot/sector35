import { beforeEach, describe, expect, test, vi } from "vitest";
import { alpacaSource, openStream, testKey, type Creds } from "./alpaca.ts";
import { clearKey, loadKey, saveKey } from "./key-store.ts";
import { ownerSource } from "./owner.ts";
import { liveTag } from "./types.ts";

const CREDS: Creds = { id: "test-id", secret: "test-secret" };
const NOW = Date.UTC(2026, 11, 23, 15, 0, 0);
const ago = (seconds: number) => new Date(NOW - seconds * 1000).toISOString();
const json = (body: unknown, status = 200) => new Response(JSON.stringify(body), { status });

describe("live tag", () => {
  test("a trade in the last 60 seconds is live", () => {
    expect(liveTag(ago(60), NOW)).toBe("LIVE · IEX");
  });

  test("last trade over 60 seconds old is not tagged LIVE", () => {
    expect(liveTag(ago(61), NOW)).toBe("LAST TRADE · IEX");
  });

  test("a trade stamped well in the future, from a wrong clock, is not live", () => {
    expect(liveTag(ago(-120), NOW)).toBe("LAST TRADE · IEX");
  });
});

describe("Alpaca quotes", () => {
  const source = (fetcher: typeof fetch) => alpacaSource(CREDS, fetcher, () => NOW);

  test("market closed shows the last trade time and no LIVE tag", async () => {
    const at = ago(16 * 3600);
    const [quote] = await source(async () => json({ LLY: { latestTrade: { p: 10.5, t: at } } })).quote(["LLY"]);
    expect(quote).toEqual({ symbol: "LLY", price: 10.5, at, tag: "LAST TRADE · IEX" });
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
    const close = openStream(CREDS, symbols, { onTrade, onState }, FakeSocket as unknown as typeof WebSocket, () => NOW);
    return { onTrade, onState, close, socket: FakeSocket.last };
  };

  test("signs in, subscribes, then passes on trades", () => {
    const { socket, onTrade, onState } = start();
    socket.say({ T: "success", msg: "connected" });
    socket.say({ T: "success", msg: "authenticated" });
    expect(JSON.parse(socket.sent[1]!)).toEqual({ action: "subscribe", trades: ["LLY"] });
    socket.say({ T: "t", S: "LLY", p: 11, t: ago(1) }, { T: "q", S: "LLY" });
    expect(onTrade.mock.calls).toEqual([[{ symbol: "LLY", price: 11, at: ago(1), tag: "LIVE · IEX" }]]);
    expect(onState).toHaveBeenCalledWith("live");
  });

  test("never asks for more than the 30 symbols the free plan allows", () => {
    const { socket } = start(Array.from({ length: 50 }, (_, i) => `S${i}`));
    socket.say({ T: "success", msg: "authenticated" });
    expect(JSON.parse(socket.sent.at(-1)!).trades).toHaveLength(30);
  });

  test("a dropped connection is reported", () => {
    const { socket, onState } = start();
    socket.close();
    expect(onState).toHaveBeenLastCalledWith("dropped");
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
    expect(quotes[0]).toEqual({ symbol: "LLY", price: 10.5, at: file.closed_at, tag: "CLOSE" });
    expect(quotes[1]).toEqual({ symbol: "ZZZZQ", reason: "No close stored for 2026-12-22" });
  });

  test("logged out and not pulled yet are told apart", async () => {
    const reason = async (status: number) =>
      (await ownerSource(async () => new Response(null, { status })).quote(["LLY"]))[0];
    expect(await reason(401)).toEqual({ symbol: "LLY", reason: "Log in to see closing prices" });
    expect(await reason(404)).toEqual({ symbol: "LLY", reason: "No closing prices yet. Run: npm run data:pull" });
  });
});
