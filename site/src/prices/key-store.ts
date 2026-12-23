import type { Creds } from "./alpaca.ts";

/** Keeps the viewer's Alpaca key in this tab only. Closing the tab forgets it. */

const NAME = "s35.alpaca";

export function saveKey(creds: Creds): void {
  sessionStorage.setItem(NAME, JSON.stringify({ id: creds.id.trim(), secret: creds.secret.trim() }));
}

export function loadKey(): Creds | null {
  try {
    const saved = JSON.parse(sessionStorage.getItem(NAME) ?? "null") as Partial<Creds> | null;
    return saved?.id && saved.secret ? { id: saved.id, secret: saved.secret } : null;
  } catch {
    return null;
  }
}

export function clearKey(): void {
  sessionStorage.removeItem(NAME);
}
