/** One shape for every price, whichever mode it came from. */

export type Tag = "LIVE · IEX" | "LAST TRADE · IEX" | "DELAYED 15 MIN" | "CLOSE";
/** Holds when and where, never a tag: whether a price is live depends on when you look. */
export type Quote = { symbol: string; price: number; at: string; from: "iex" | "close" };
export type NoQuote = { symbol: string; reason: string };

/** A paid display license would plug in here as one more source. */
export interface PriceSource {
  quote(symbols: string[]): Promise<(Quote | NoQuote)[]>;
}

export const isQuote = (q: Quote | NoQuote): q is Quote => "price" in q;
export const isPrice = (value: unknown): value is number =>
  typeof value === "number" && Number.isFinite(value) && value > 0;

const LIVE_MS = 60_000;

/** Only a trade from the last minute counts as live. Work this out every time a price is drawn. */
export function tagOf(quote: Quote, now: number): Tag {
  if (quote.from === "close") return "CLOSE";
  const age = now - Date.parse(quote.at);
  return age >= -5_000 && age <= LIVE_MS ? "LIVE · IEX" : "LAST TRADE · IEX";
}
