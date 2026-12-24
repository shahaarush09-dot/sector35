import { expect, test } from "vitest";
import { score } from "./score.ts";

test("only answers on the random sample count", () => {
  const got = score([
    { shown: "A5", answer: "A5", random: true },
    { shown: "A5", answer: "C5", random: true },
    { shown: "B1", answer: "B2", random: false },
  ]);
  expect(got).toMatchObject({ right: 1, checked: 2 });
});

test("the range matches a published Wilson interval", () => {
  // 95 right out of 100: 88.8% to 97.8%, the standard textbook value
  const { low, high } = score(Array.from({ length: 100 }, (_, n) => ({ shown: "A5", answer: n < 95 ? "A5" : "B1", random: true })))!;
  expect(low).toBeCloseTo(0.888, 3);
  expect(high).toBeCloseTo(0.978, 3);
});

test("no answers gives no score, not zero", () => {
  expect(score([])).toBeNull();
});
