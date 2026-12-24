import { createHmac, randomBytes, scrypt, timingSafeEqual, type ScryptOptions } from "node:crypto";

/** Password hashing and signed sessions for the single owner. */

export const SESSION_MS = 12 * 60 * 60 * 1000;
export const COOKIE = "s35_session";
/** Marks a browser that has logged in before. It opens nothing. It only counts tries separately. */
export const DEVICE_COOKIE = "s35_device";
export const DEVICE_MS = 365 * 24 * 60 * 60 * 1000;

const COST = { N: 2 ** 17, r: 8, p: 1 };
const KEY_BYTES = 32;

function derive(password: string, salt: Buffer, cost: typeof COST): Promise<Buffer> {
  const options: ScryptOptions = { ...cost, maxmem: 256 * 1024 * 1024 };
  return new Promise((resolve, reject) =>
    scrypt(password.normalize("NFKC"), salt, KEY_BYTES, options, (err, key) =>
      err ? reject(err) : resolve(key),
    ),
  );
}

export async function hashPassword(password: string, cost = COST): Promise<string> {
  const salt = randomBytes(16);
  const key = await derive(password, salt, cost);
  const { N, r, p } = cost;
  return ["scrypt", N, r, p, salt.toString("base64url"), key.toString("base64url")].join("$");
}

export async function verifyPassword(password: string, stored: string): Promise<boolean> {
  const [scheme, n, r, p, salt, key] = stored.split("$");
  if (scheme !== "scrypt" || !salt || !key) return false;
  const expected = Buffer.from(key, "base64url");
  if (expected.length !== KEY_BYTES) return false;
  try {
    const cost = { N: Number(n), r: Number(r), p: Number(p) };
    const actual = await derive(password, Buffer.from(salt, "base64url"), cost);
    return timingSafeEqual(actual, expected);
  } catch {
    return false;
  }
}

function sign(payload: string, secret: string): string {
  if (secret.length < 32) throw new Error("SESSION_SECRET is missing or too short");
  return createHmac("sha256", secret).update(payload).digest("base64url");
}

export function issueSession(now: number, secret: string): string {
  const payload = `v1.${now + SESSION_MS}`;
  return `${payload}.${sign(payload, secret)}`;
}

export function readSession(
  token: string,
  now: number,
  secret: string,
): { expiresAt: number } | null {
  const match = /^(v1\.(\d{1,16}))\.([\w-]{43})$/.exec(token);
  if (!match) return null;
  const [, payload = "", expiry, signature = ""] = match;
  if (!timingSafeEqual(Buffer.from(sign(payload, secret)), Buffer.from(signature))) return null;
  const expiresAt = Number(expiry);
  return now < expiresAt ? { expiresAt } : null;
}

function cookieFrom(req: Request, wanted: string): string | null {
  for (const part of (req.headers.get("cookie") ?? "").split(";")) {
    const [name, ...value] = part.trim().split("=");
    if (name === wanted) return value.join("=");
  }
  return null;
}

export function sessionFrom(req: Request, now: number, secret: string) {
  const token = cookieFrom(req, COOKIE);
  return token === null ? null : readSession(token, now, secret);
}

export function issueDevice(now: number, secret: string, id: string | null): string {
  const payload = `d1.${id ?? randomBytes(16).toString("base64url")}.${now + DEVICE_MS}`;
  return `${payload}.${sign(payload, secret)}`;
}

/** The browser's id, or null if it never logged in here. */
export function deviceFrom(req: Request, now: number, secret: string): string | null {
  const token = cookieFrom(req, DEVICE_COOKIE) ?? "";
  const match = /^(d1\.([\w-]{22})\.(\d{1,16}))\.([\w-]{43})$/.exec(token);
  if (!match) return null;
  const [, payload = "", id = "", expiry, signature = ""] = match;
  if (!timingSafeEqual(Buffer.from(sign(payload, secret)), Buffer.from(signature))) return null;
  return now < Number(expiry) ? id : null;
}
