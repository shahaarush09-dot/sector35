import { expect, test } from "vitest";
import { localUrl } from "./local-url.ts";

const HERE = "http://localhost:5173";

test("ordinary paths keep their query", () => {
  expect(localUrl("/api/login?x=1", HERE)?.href).toBe(`${HERE}/api/login?x=1`);
});

test("a path can never choose the host", () => {
  const url = localUrl("//evil.com/api/login", HERE);
  expect(url?.origin).toBe(HERE);
  expect(url?.pathname).not.toBe("/api/login");
});

test.each([undefined, "", "*", "http://evil.com/api/login", "@evil.com/api/login", ".evil.com/x", "\\\\evil.com/x"])(
  "%j is refused without throwing",
  (raw) => expect(localUrl(raw, HERE)).toBeNull(),
);

test("bare slashes don't throw", () => {
  expect(localUrl("//", HERE)?.origin).toBe(HERE);
});
