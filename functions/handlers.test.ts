import { mkdtemp, mkdir, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { beforeAll, beforeEach, describe, expect, test } from "vitest";
import { MemoryAttempts } from "./attempts.ts";
import { hashPassword, issueSession } from "./auth.ts";
import { nodeHeaders } from "./headers.ts";
import { handleLogin, handleLogout, type LoginDeps } from "./login.ts";
import { folderStore, handlePrivate, type PrivateDeps } from "./private.ts";

const SECRET = "s".repeat(64);
const PASSWORD = "correct horse battery";
const T0 = Date.UTC(2026, 11, 23, 12);
const ORIGIN = "http://localhost:5173";
let now = T0;
let passwordHash = "";
let login: LoginDeps;
let priv: PrivateDeps;

beforeAll(async () => {
  // Cheap on purpose. auth.test.ts covers the full-strength hash.
  passwordHash = await hashPassword(PASSWORD, { N: 1024, r: 8, p: 1 });
  const base = await mkdtemp(join(tmpdir(), "s35-"));
  await writeFile(join(base, "outside.json"), '"OUTSIDE"');
  await mkdir(join(base, "private", "prices"), { recursive: true });
  await writeFile(join(base, "private", "prices", "close.json"), '{"secret":"INSIDE"}');
  priv = { sessionSecret: SECRET, now: () => now, store: folderStore(join(base, "private")) };
});

beforeEach(() => {
  now = T0;
  login = { passwordHash, sessionSecret: SECRET, now: () => now, attempts: new MemoryAttempts() };
});

const tryLogin = (password: unknown, headers: Record<string, string> = {}) =>
  handleLogin(
    new Request(`${ORIGIN}/api/login`, {
      method: "POST",
      headers: { "content-type": "application/json", origin: ORIGIN, ...headers },
      body: JSON.stringify({ password }),
    }),
    login,
  );

const getPrivate = (path: string, cookie?: string) =>
  handlePrivate(new Request(`${ORIGIN}${path}`, cookie ? { headers: { cookie } } : {}), priv);

const goodCookie = () => `s35_session=${issueSession(now, SECRET)}`;

describe("private data", () => {
  test("no cookie gets 401 with an empty body, even by direct URL", async () => {
    const res = await getPrivate("/api/private/prices/close.json");
    expect(res.status).toBe(401);
    expect(await res.text()).toBe("");
  });

  test("a missing file looks the same as a real one when logged out", async () => {
    expect((await getPrivate("/api/private/nope.json")).status).toBe(401);
  });

  test("tampered cookie gets 401", async () => {
    expect((await getPrivate("/api/private/prices/close.json", `${goodCookie()}x`)).status).toBe(401);
  });

  test("expired cookie gets 401", async () => {
    const cookie = goodCookie();
    now = T0 + 13 * 3_600_000;
    expect((await getPrivate("/api/private/prices/close.json", cookie)).status).toBe(401);
  });

  test("logged in gets the file, marked never to be cached", async () => {
    const res = await getPrivate("/api/private/prices/close.json", goodCookie());
    expect(res.status).toBe(200);
    expect(await res.json()).toEqual({ secret: "INSIDE" });
    expect(res.headers.get("cache-control")).toBe("no-store");
  });

  test.each([
    "/api/private/..%2foutside.json",
    "/api/private/%2e%2e/outside.json",
    "/api/private/%2e%2e%2foutside.json",
    "/api/private/..%5coutside.json",
    "/api/private/prices/..%2f..%2foutside.json",
    "/api/private/C:%2fWindows%2fwin.ini",
    "/api/private/%00",
    "/api/private/%E0%A4%A",
    "/api/private/prices",
    "/api/private/",
  ])("%s gets 404 and reads nothing", async (path) => {
    const res = await getPrivate(path, goodCookie());
    expect(res.status).toBe(404);
    expect(await res.text()).toBe("");
  });
});

describe("login", () => {
  test("cookie is HttpOnly, Secure, SameSite=Strict and expires", async () => {
    const res = await tryLogin(PASSWORD);
    expect(res.status).toBe(204);
    const cookie = res.headers.get("set-cookie") ?? "";
    for (const part of ["HttpOnly", "Secure", "SameSite=Strict", "Max-Age=43200", "Path=/"]) {
      expect(cookie).toContain(part);
    }
    const opened = await getPrivate("/api/private/prices/close.json", cookie.split(";")[0]);
    expect(opened.status).toBe(200);
  });

  test("wrong password gets 401 and no cookie", async () => {
    const res = await tryLogin("nope");
    expect(res.status).toBe(401);
    expect(res.headers.get("set-cookie")).toBeNull();
  });

  test("sixth try in 15 minutes gets 429, even with the right password", async () => {
    for (let i = 0; i < 5; i++) expect((await tryLogin("nope")).status).toBe(401);
    expect((await tryLogin(PASSWORD)).status).toBe(429);
    now = T0 + 15 * 60_000 + 1;
    expect((await tryLogin(PASSWORD)).status).toBe(204);
  });

  test("six wrong tries at the same moment can't slip past the limit", async () => {
    const codes = await Promise.all(Array.from({ length: 12 }, () => tryLogin("nope")));
    expect(codes.filter((r) => r.status === 401)).toHaveLength(5);
  });

  test("a success clears earlier failures", async () => {
    for (let i = 0; i < 4; i++) await tryLogin("nope");
    expect((await tryLogin(PASSWORD)).status).toBe(204);
    for (let i = 0; i < 4; i++) expect((await tryLogin("nope")).status).toBe(401);
  });

  const cookiesOf = (res: Response) => res.headers.getSetCookie().map((c) => c.split(";")[0] ?? "");
  const deviceOf = (res: Response) =>
    cookiesOf(res).find((c) => c.startsWith("s35_device=")) ?? "";

  test("a stranger's wrong guesses don't lock out a browser that logged in before", async () => {
    const cookie = deviceOf(await tryLogin(PASSWORD));
    for (let i = 0; i < 6; i++) await tryLogin("nope");
    expect((await tryLogin(PASSWORD)).status).toBe(429);
    expect((await tryLogin(PASSWORD, { cookie })).status).toBe(204);
  });

  test("a known browser gets five tries too, and doesn't use up anyone else's", async () => {
    const cookie = deviceOf(await tryLogin(PASSWORD));
    for (let i = 0; i < 5; i++) expect((await tryLogin("nope", { cookie })).status).toBe(401);
    expect((await tryLogin(PASSWORD, { cookie })).status).toBe(429);
    expect((await tryLogin(PASSWORD)).status).toBe(204);
  });

  test("a made-up, changed or expired device cookie counts as a stranger", async () => {
    const real = deviceOf(await tryLogin(PASSWORD));
    const changed = real.replace(/^(s35_device=d1\.)./, "$1!");
    for (let i = 0; i < 5; i++) await tryLogin("nope");
    for (const cookie of ["s35_device=d1.abc.9999999999999.x", changed, `${real}x`]) {
      expect((await tryLogin(PASSWORD, { cookie })).status).toBe(429);
    }
    now = T0 + 366 * 24 * 3_600_000;
    for (let i = 0; i < 5; i++) await tryLogin("nope");
    expect((await tryLogin(PASSWORD, { cookie: real })).status).toBe(429);
  });

  test("the dev server sends both cookies, not just the last", async () => {
    const sent = nodeHeaders(await tryLogin(PASSWORD));
    expect(sent["set-cookie"]).toHaveLength(2);
    expect(sent["cache-control"]).toBe("no-store");
  });

  test("the device cookie opens nothing by itself", async () => {
    const device = deviceOf(await tryLogin(PASSWORD));
    const token = device.replace("s35_device=", "");
    const path = "/api/private/prices/close.json";
    expect((await getPrivate(path, device)).status).toBe(401);
    expect((await getPrivate(path, `s35_session=${token}`)).status).toBe(401);
  });

  test("another site can't post to the login", async () => {
    expect((await tryLogin(PASSWORD, { origin: "https://evil.test" })).status).toBe(403);
  });

  test.each([undefined, 5, "", "x".repeat(2000)])("odd password input is just a 401", async (pw) => {
    expect((await tryLogin(pw)).status).toBe(401);
  });

  test("not being set up yet is a clear 503, never an open door", async () => {
    login.passwordHash = "";
    const res = await tryLogin("");
    expect(res.status).toBe(503);
    expect(await res.text()).toContain("npm run owner:password");
  });

  test("GET is refused", async () => {
    expect((await handleLogin(new Request(`${ORIGIN}/api/login`), login)).status).toBe(405);
  });

  test("logout expires the cookie, but only when our own page asks", () => {
    const ask = (origin: string) =>
      handleLogout(new Request(`${ORIGIN}/api/logout`, { method: "POST", headers: { origin } }));
    expect(ask(ORIGIN).headers.get("set-cookie")).toContain("Max-Age=0");
    expect(ask("https://evil.test").status).toBe(403);
    expect(ask("https://evil.test").headers.get("set-cookie")).toBeNull();
    expect(handleLogout(new Request(`${ORIGIN}/api/logout`)).status).toBe(405);
  });
});
