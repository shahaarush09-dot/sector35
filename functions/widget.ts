/**
 * Serves one TradingView widget on a page of its own, from a different origin than the site. The
 * browser then keeps TradingView's script away from our storage, where a Live Mode key is kept.
 * Locally that origin is the next port up. At launch it is GitHub Pages.
 * (A sandbox with no origin at all is stricter, but the widget never finishes loading in one.)
 */

const SYMBOL = /^[A-Z]{2,10}:[A-Z0-9.-]{1,12}$/;
const SCRIPT = "https://s3.tradingview.com/external-embedding/embed-widget-single-quote.js";
const POLICY = [
  "default-src 'none'",
  "script-src https://s3.tradingview.com",
  "style-src 'unsafe-inline'",
  "frame-src https://www.tradingview-widget.com https://s.tradingview.com",
  "connect-src 'none'",
  "base-uri 'none'",
  "form-action 'none'",
].join("; ");

export function handleWidget(req: Request, siteOrigin: string): Response {
  const query = new URL(req.url).searchParams;
  const symbol = query.get("symbol") ?? "";
  if (!SYMBOL.test(symbol)) return new Response("Unknown symbol", { status: 400 });

  const colorTheme = query.get("theme") === "dark" ? "dark" : "light";
  const config = JSON.stringify({ symbol, width: "100%", isTransparent: false, colorTheme, locale: "en" });
  const page = `<!doctype html>
<html lang="en">
<meta charset="utf-8">
<title>${symbol} quote from TradingView</title>
<style>body { margin: 0; font: 12px system-ui, sans-serif; } a { color: inherit; }</style>
<div class="tradingview-widget-container">
  <div class="tradingview-widget-container__widget"></div>
  <div class="tradingview-widget-copyright"><a href="https://www.tradingview.com/" rel="noopener nofollow" target="_blank">Quote by TradingView</a></div>
  <script type="text/javascript" src="${SCRIPT}" async>${config}</script>
</div>
</html>`;
  return new Response(page, {
    headers: {
      "content-type": "text/html; charset=utf-8",
      "content-security-policy": `${POLICY}; frame-ancestors ${siteOrigin}`,
      "referrer-policy": "strict-origin-when-cross-origin",
      "x-content-type-options": "nosniff",
    },
  });
}
