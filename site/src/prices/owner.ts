import { isPrice, type PriceSource } from "./types.ts";

/** Owner Mode: nightly closes, served only after login. */

type Closes = { date: string; closed_at: string; source: string; closes: Record<string, number> };

export function ownerSource(fetcher: typeof fetch = (...a) => fetch(...a)): PriceSource {
  return {
    async quote(symbols) {
      const none = (reason: string) => symbols.map((symbol) => ({ symbol, reason }));
      let file: Closes;
      try {
        const res = await fetcher("/api/private/closes.json", { cache: "no-store" });
        if (res.status === 401) return none("Log in to see closing prices");
        if (res.status === 404) return none("No closing prices yet. Run: npm run data:pull");
        if (!res.ok) return none(`The server answered ${res.status}`);
        file = (await res.json()) as Closes;
      } catch {
        return none("Couldn't reach the local server");
      }
      return symbols.map((symbol) => {
        const price = file.closes[symbol];
        return isPrice(price)
          ? { symbol, price, at: file.closed_at, from: "close" }
          : { symbol, reason: `No close stored for ${file.date}` };
      });
    },
  };
}
