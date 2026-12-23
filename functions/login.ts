import type { AttemptStore } from "./attempts.ts";
import { COOKIE, issueSession, SESSION_MS, verifyPassword } from "./auth.ts";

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

  if (!(await deps.attempts.take("owner", deps.now()))) return empty(429, { "retry-after": "900" });
  if (typeof password !== "string" || password.length === 0 || password.length > 1024) {
    return empty(401);
  }
  if (!(await verifyPassword(password, deps.passwordHash))) return empty(401);

  await deps.attempts.clear("owner");
  const token = issueSession(deps.now(), deps.sessionSecret);
  return empty(204, {
    "set-cookie": `${COOKIE}=${token}; Max-Age=${SESSION_MS / 1000}; ${ATTRIBUTES}`,
  });
}

export function handleLogout(req: Request): Response {
  if (req.method !== "POST") return empty(405, { allow: "POST" });
  if (req.headers.get("origin") !== new URL(req.url).origin) return empty(403);
  return empty(204, { "set-cookie": `${COOKIE}=; Max-Age=0; ${ATTRIBUTES}` });
}
