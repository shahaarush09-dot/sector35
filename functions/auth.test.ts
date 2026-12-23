import { describe, expect, test } from "vitest";
import { hashPassword, issueSession, readSession, verifyPassword } from "./auth.ts";

const SECRET = "s".repeat(64);
const T0 = Date.UTC(2026, 11, 23, 12);
const HOUR = 3_600_000;

describe("password hash", () => {
  test("right password passes, wrong one fails, and the hash hides it", async () => {
    const hash = await hashPassword("correct horse battery");
    expect(hash).not.toContain("correct");
    expect(hash).toMatch(/^scrypt\$131072\$8\$1\$/);
    expect(await verifyPassword("correct horse battery", hash)).toBe(true);
    expect(await verifyPassword("correct horse batterz", hash)).toBe(false);
  });

  test("same password hashes differently each time", async () => {
    expect(await hashPassword("a long password")).not.toBe(await hashPassword("a long password"));
  });

  test.each(["", "junk", "scrypt$1$2$3"])("malformed hash %j fails closed", async (bad) => {
    expect(await verifyPassword("anything", bad)).toBe(false);
  });
});

describe("session", () => {
  test("is valid until 12 hours, then expires", () => {
    const token = issueSession(T0, SECRET);
    expect(readSession(token, T0 + 12 * HOUR - 1, SECRET)).toEqual({ expiresAt: T0 + 12 * HOUR });
    expect(readSession(token, T0 + 12 * HOUR, SECRET)).toBeNull();
  });

  test("a changed expiry, another secret or junk is rejected", () => {
    const token = issueSession(T0, SECRET);
    const later = token.replace(String(T0 + 12 * HOUR), String(T0 + 99 * HOUR));
    expect(later).not.toBe(token);
    expect(readSession(later, T0, SECRET)).toBeNull();
    expect(readSession(token, T0, "x".repeat(64))).toBeNull();
    for (const junk of ["", ".", "a.b", `${token}x`]) expect(readSession(junk, T0, SECRET)).toBeNull();
  });

  test("a short secret is refused outright", () => {
    expect(() => issueSession(T0, "short")).toThrow(/SESSION_SECRET/);
  });
});
