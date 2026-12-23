/** Security headers for every page of the site. The key page may talk only to the hosts here. */

export const PAGES_HOST = "https://shahaarush09-dot.github.io";

export const siteHeaders = (widgetOrigin: string): Record<string, string> => ({
  "content-security-policy": [
    "default-src 'none'",
    "script-src 'self'",
    "style-src 'self' 'unsafe-inline'",
    "img-src 'self' data:",
    "font-src 'self'",
    `connect-src 'self' ${PAGES_HOST} https://data.alpaca.markets wss://stream.data.alpaca.markets`,
    `frame-src ${widgetOrigin}`,
    "base-uri 'none'",
    "form-action 'self'",
    "frame-ancestors 'none'",
  ].join("; "),
  "referrer-policy": "strict-origin-when-cross-origin",
  "x-content-type-options": "nosniff",
});
