/**
 * Turns a raw request path into a URL on our own origin, or null if it isn't one. Resolving the
 * path against a base would let "//evil.com/x" choose its own host, and "//" would throw.
 */
export function localUrl(raw: string | undefined, origin: string): URL | null {
  if (!raw?.startsWith("/")) return null;
  try {
    const url = new URL(origin + raw);
    return url.origin === origin ? url : null;
  } catch {
    return null;
  }
}
