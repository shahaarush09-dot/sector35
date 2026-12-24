export type Answer = { shown: string | null; answer: string | null; random: boolean; by: string };

/** How often the rules were right on the random sample, with a 95% range (Wilson). */
export function score(answers: Answer[]): { right: number; checked: number; low: number; high: number; byPerson: number } | null {
  const sample = answers.filter((a) => a.random);
  const n = sample.length;
  if (n === 0) return null;
  const right = sample.filter((a) => a.shown === a.answer).length;
  const byPerson = sample.filter((a) => a.by !== "Claude").length;
  const z = 1.96;
  const p = right / n;
  const middle = p + (z * z) / (2 * n);
  const spread = z * Math.sqrt((p * (1 - p)) / n + (z * z) / (4 * n * n));
  const scale = 1 + (z * z) / n;
  return { right, checked: n, low: (middle - spread) / scale, high: (middle + spread) / scale, byPerson };
}
