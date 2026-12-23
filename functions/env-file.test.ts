import { expect, test } from "vitest";
import { setValue } from "./env-file.ts";

test("replaces the value in place and leaves every other line alone", () => {
  const before = "# note\r\nA=1\r\nSESSION_SECRET=\r\nB=2\r\n";
  expect(setValue(before, "SESSION_SECRET", "x$1$&y")).toBe(
    "# note\r\nA=1\r\nSESSION_SECRET=x$1$&y\r\nB=2\r\n",
  );
});

test("adds the setting when it isn't there, even without a final newline", () => {
  expect(setValue("A=1", "B", "2")).toBe("A=1\nB=2\n");
  expect(setValue("", "B", "2")).toBe("B=2\n");
});
