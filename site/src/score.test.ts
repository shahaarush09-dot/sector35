import { expect, test } from "vitest";
import { needsCheck, score } from "./score.ts";

test("only answers on the random sample count", () => {
  const got = score([
    { shown: "A5", answer: "A5", random: true, by: "Aarush" },
    { shown: "A5", answer: "C5", random: true, by: "Aarush" },
    { shown: "B1", answer: "B2", random: false, by: "Aarush" },
  ]);
  expect(got).toMatchObject({ right: 1, checked: 2 });
});

test("says who judged, so a model's answers never pass as a person's", () => {
  const got = score([
    { shown: "A5", answer: "A5", random: true, by: "Claude" },
    { shown: "A5", answer: "C5", random: true, by: "Claude" },
    { shown: "B1", answer: "B1", random: true, by: "Aarush" },
    { shown: "B1", answer: "B2", random: false, by: "Aarush" },
  ]);
  expect(got).toMatchObject({ right: 2, checked: 3, byPerson: 1 });
});

test("the range matches a published Wilson interval", () => {
  // 95 right out of 100: 88.8% to 97.8%, the standard textbook value
  const { low, high } = score(Array.from({ length: 100 }, (_, n) => ({ shown: "A5", answer: n < 95 ? "A5" : "B1", random: true, by: "Aarush" })))!;
  expect(low).toBeCloseTo(0.888, 3);
  expect(high).toBeCloseTo(0.978, 3);
});

test("a company waits for a check until it is answered, and again if the rules move it", () => {
  const answers = { a: { shown: "A5", answer: "A5", random: false, by: "Claude" }, b: { shown: "A5", answer: "B3", random: false, by: "Aarush" } };
  expect(needsCheck({ key: "new", address: "A5" }, answers)).toBe(true);
  expect(needsCheck({ key: "a", address: "A5" }, answers)).toBe(false);
  expect(needsCheck({ key: "a", address: "A4" }, answers)).toBe(true);
  expect(needsCheck({ key: "b", address: "A5" }, answers)).toBe(false);
});

test("no answers gives no score, not zero", () => {
  expect(score([])).toBeNull();
});
