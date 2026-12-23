import { isPrice, type NoQuote, type PriceSource, type Quote } from "./types.ts";

/** Live Mode. The viewer's browser talks straight to Alpaca, and the key goes nowhere else. */

export type Creds = { id: string; secret: string };
export type StreamState = "connecting" | "live" | "refused" | "dropped";
type Snapshots = Record<string, { latestTrade?: { p?: unknown; t?: unknown } | null } | null>;

const SNAPSHOTS = "https://data.alpaca.markets/v2/stocks/snapshots";
const STREAM = "wss://stream.data.alpaca.markets/v2/iex";
const FREE_STREAM_LIMIT = 30;
// Wait twice as long after each failed try, so an outage at Alpaca is never hammered.
const FIRST_RETRY_MS = 2_000;
const LAST_RETRY_MS = 60_000;

const headers = (creds: Creds) => ({ "APCA-API-KEY-ID": creds.id, "APCA-API-SECRET-KEY": creds.secret });

const request = (creds: Creds): RequestInit => ({
  headers: headers(creds),
  cache: "no-store",
  signal: AbortSignal.timeout(15_000),
});

const REASONS: Record<number, string> = {
  401: "Alpaca didn't accept this key",
  403: "Alpaca didn't accept this key",
  429: "Alpaca's limit was reached. Try again in a minute",
};

function toQuote(symbol: string, price: unknown, at: unknown): Quote | NoQuote {
  if (!isPrice(price) || typeof at !== "string" || Number.isNaN(Date.parse(at))) {
    return { symbol, reason: "No IEX trade for this symbol" };
  }
  return { symbol, price, at, from: "iex" };
}

export function alpacaSource(
  creds: Creds,
  fetcher: typeof fetch = (...a) => fetch(...a),
): PriceSource {
  return {
    async quote(symbols) {
      const none = (reason: string) => symbols.map((symbol) => ({ symbol, reason }));
      const url = `${SNAPSHOTS}?feed=iex&symbols=${encodeURIComponent(symbols.join(","))}`;
      let body: Snapshots;
      try {
        const res = await fetcher(url, request(creds));
        if (!res.ok) return none(REASONS[res.status] ?? `Alpaca answered ${res.status}`);
        body = (await res.json()) as Snapshots;
      } catch {
        return none("Couldn't reach Alpaca");
      }
      return symbols.map((symbol) => {
        const trade = body[symbol]?.latestTrade;
        return toQuote(symbol, trade?.p, trade?.t);
      });
    },
  };
}

export async function testKey(
  creds: Creds,
  fetcher: typeof fetch = (...a) => fetch(...a),
): Promise<"ok" | "rejected" | "unreachable"> {
  try {
    const res = await fetcher(`${SNAPSHOTS}?feed=iex&symbols=SPY`, request(creds));
    if (res.ok) return "ok";
    return res.status === 401 || res.status === 403 ? "rejected" : "unreachable";
  } catch {
    return "unreachable";
  }
}

export function openStream(
  creds: Creds,
  symbols: string[],
  on: { onTrade: (quote: Quote) => void; onState: (state: StreamState) => void },
  Socket: typeof WebSocket = WebSocket,
): () => void {
  let open = true;
  let refused = false;
  let drops = 0;
  let retry: ReturnType<typeof setTimeout> | undefined;
  let socket: WebSocket;

  const connect = () => {
    const current = new Socket(STREAM);
    socket = current;
    on.onState("connecting");

    current.onmessage = (event: MessageEvent) => {
      if (!open) return;
      const messages = JSON.parse(String(event.data)) as Record<string, unknown>[];
      for (const m of messages) {
        if (m.T === "success" && m.msg === "connected") {
          current.send(JSON.stringify({ action: "auth", key: creds.id, secret: creds.secret }));
        } else if (m.T === "success" && m.msg === "authenticated") {
          current.send(JSON.stringify({ action: "subscribe", trades: symbols.slice(0, FREE_STREAM_LIMIT) }));
          drops = 0;
          on.onState("live");
        } else if (m.T === "error") {
          refused = true;
          on.onState("refused");
        } else if (m.T === "t") {
          const quote = toQuote(String(m.S), m.p, m.t);
          if ("price" in quote) on.onTrade(quote);
        }
      }
    };
    current.onclose = () => {
      if (!open || refused) return;
      on.onState("dropped");
      retry = setTimeout(connect, Math.min(FIRST_RETRY_MS * 2 ** drops, LAST_RETRY_MS));
      drops += 1;
    };
  };
  connect();

  return () => {
    open = false;
    clearTimeout(retry);
    socket.close();
  };
}
