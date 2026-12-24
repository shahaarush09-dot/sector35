import type { AttemptStore } from "./attempts.ts";
import {
  COOKIE,
  DEVICE_COOKIE,
  DEVICE_MS,
  deviceFrom,
  issueDevice,
  issueSession,
  SESSION_MS,
  verifyPassword,
} from "./auth.ts";

export interface LoginDeps {
  passwordHash: string;
  sessionSecret: string;
  now: () => number;
  attempts: AttemptStore;
}

const ATTRIBUTES = "Path=/; HttpOnly; Secure; SameSite=Strict";
const empty = (status: number, headers: Record<string, string> = {}) =>
  new Response(null, { status, headers: { "cache-control": "no-store", ...headers } });

export async function handleLogin(req: Request, deps: LoginDeps): Promise<Response> {
  if (req.method !== "POST") return empty(405, { allow: "POST" });
  if (req.headers.get("origin") !== new URL(req.url).origin) return empty(403);
  if (!deps.passwordHash || !deps.sessionSecret) {
    return new Response("Owner login isn't set up. Run: npm run owner:password", { status: 503 });
  }

  const body: unknown = await req.json().catch(() => null);
  const password = (body as { password?: unknown } | null)?.password;

  // A browser that has logged in before has its own five tries, so a stranger can't lock it out.
  const device = deviceFrom(req, deps.now(), deps.sessionSecret);
  const counter = device ? `device:${device}` : "strangers";
  if (!(await deps.attempts.take(counter, deps.now()))) return empty(429, { "retry-after": "900" });
  if (typeof password !== "string" || password.length === 0 || password.length > 1024) {
    return empty(401);
  }
  if (!(await verifyPassword(password, deps.passwordHash))) return empty(401);

  await deps.attempts.clear(counter);
  const res = empty(204);
  const give = (name: string, token: string, ms: number) =>
    res.headers.append("set-cookie", `${name}=${token}; Max-Age=${ms / 1000}; ${ATTRIBUTES}`);
  give(COOKIE, issueSession(deps.now(), deps.sessionSecret), SESSION_MS);
  give(DEVICE_COOKIE, issueDevice(deps.now(), deps.sessionSecret, device), DEVICE_MS);
  return res;
}

export function handleLogout(req: Request): Response {
  if (req.method !== "POST") return empty(405, { allow: "POST" });
  if (req.headers.get("origin") !== new URL(req.url).origin) return empty(403);
  return empty(204, { "set-cookie": `${COOKIE}=; Max-Age=0; ${ATTRIBUTES}` });
}
