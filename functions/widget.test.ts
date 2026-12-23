import { expect, test } from "vitest";
import { handleWidget } from "./widget.ts";

const SITE = "http://localhost:5173";
const get = (query: string) => handleWidget(new Request(`http://localhost:5174/widget${query}`), SITE);

test("the widget page runs only TradingView's script and can be framed only by our site", async () => {
  const res = get("?symbol=NYSE:LLY&theme=light");
  const csp = res.headers.get("content-security-policy") ?? "";
  expect(csp).toContain("script-src https://s3.tradingview.com;");
  expect(csp).toContain(`frame-ancestors ${SITE}`);
  expect(csp).toContain("connect-src 'none'");
  const html = await res.text();
  expect(html).toContain('"symbol":"NYSE:LLY"');
  expect(html).toContain("tradingview.com");
});

test.each(["", "?symbol=", "?symbol=%3C/script%3E%3Cscript%3E", '?symbol=A"B', `?symbol=${"A".repeat(40)}`])(
  "%j is refused",
  (query) => expect(get(query).status).toBe(400),
);
