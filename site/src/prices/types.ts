/** One shape for every price, whichever mode it came from. */

export type Tag = "LIVE · IEX" | "LAST TRADE · IEX" | "DELAYED 15 MIN" | "CLOSE";
export type Quote = { symbol: string; price: number; at: string; tag: Tag };
export type NoQuote = { symbol: string; reason: string };

/** A paid display license would plug in here as one more source. */
export interface PriceSource {
  quote(symbols: string[]): Promise<(Quote | NoQuote)[]>;
}

export const isQuote = (q: Quote | NoQuote): q is Quote => "price" in q;
export const isPrice = (value: unknown): value is number =>
  typeof value === "number" && Number.isFinite(value) && value > 0;

const LIVE_MS = 60_000;

/** Only a trade from the last minute counts as live. Anything older says so. */
export function liveTag(at: string, now: number): Tag {
  const age = now - Date.parse(at);
  return age >= -5_000 && age <= LIVE_MS ? "LIVE · IEX" : "LAST TRADE · IEX";
}
