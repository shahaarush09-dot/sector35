import { mkdtemp, readFile, writeFile } from "node:fs/promises";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { beforeEach, describe, expect, test } from "vitest";
import { handleReview, type ReviewFiles } from "./review.ts";

const HOST = "http://localhost:5173";
let files: ReviewFiles;

beforeEach(async () => {
  const folder = await mkdtemp(join(tmpdir(), "review-"));
  files = { queue: join(folder, "queue.json"), answers: join(folder, "review.json"), overrides: join(folder, "overrides.json") };
  await writeFile(files.queue, JSON.stringify([
    { key: "cik:1", name: "Acme", address: "A5", random: true },
    { key: "name:csl", name: "CSL", address: null, random: false },
  ]));
  await writeFile(files.answers, JSON.stringify({ _note: "keep me" }));
  await writeFile(files.overrides, JSON.stringify({ _note: "keep me too", "cik:9": { address: "B1", reason: "x", date: "2026-01-01", by: "Aarush" } }));
});

const deps = () => ({ files, today: () => "2026-12-24" });
const post = (body: unknown, headers: Record<string, string> = {}) =>
  handleReview(
    new Request(`${HOST}/api/review`, {
      method: "POST",
      headers: { origin: HOST, "content-type": "application/json", ...headers },
      body: JSON.stringify(body),
    }),
    deps(),
  );
const saved = async (path: string) => JSON.parse(await readFile(path, "utf8")) as Record<string, unknown>;

describe("reading", () => {
  test("gives the queue with the answers so far", async () => {
    const res = await handleReview(new Request(`${HOST}/api/review`), deps());
    expect(await res.json()).toMatchObject({ queue: [{ key: "cik:1" }, { key: "name:csl" }], answers: {} });
  });

  test("says how to make the queue when there isn't one", async () => {
    files.queue += ".missing";
    const res = await handleReview(new Request(`${HOST}/api/review`), deps());
    expect(res.status).toBe(404);
    expect(await res.text()).toContain("npm run data:pull");
  });
});

describe("saving", () => {
  test("a right answer is recorded and changes nothing else", async () => {
    const before = await readFile(files.overrides, "utf8");
    expect((await post({ key: "cik:1", answer: "A5", reason: "" })).status).toBe(204);
    expect((await saved(files.answers))["cik:1"]).toEqual({ shown: "A5", answer: "A5", random: true, date: "2026-12-24", by: "Aarush" });
    expect(await readFile(files.overrides, "utf8")).toBe(before);
  });

  test("a correction also becomes an override, and nothing already there is lost", async () => {
    expect((await post({ key: "cik:1", answer: "C5", reason: "It sells glucose monitors" })).status).toBe(204);
    expect(await saved(files.overrides)).toEqual({
      _note: "keep me too",
      "cik:9": { address: "B1", reason: "x", date: "2026-01-01", by: "Aarush" },
      "cik:1": { address: "C5", reason: "It sells glucose monitors", date: "2026-12-24", by: "Aarush" },
    });
    expect(await saved(files.answers)).toMatchObject({ _note: "keep me", "cik:1": { shown: "A5", answer: "C5" } });
  });

  test("changing his mind back to right takes the override away", async () => {
    await post({ key: "cik:1", answer: "C5", reason: "mistake" });
    await post({ key: "cik:1", answer: "A5", reason: "" });
    expect(await saved(files.overrides)).not.toHaveProperty("cik:1");
  });

  test("two quick saves both land", async () => {
    await Promise.all([
      post({ key: "cik:1", answer: "C5", reason: "monitors" }),
      post({ key: "name:csl", answer: "A1", reason: "plasma medicines" }),
    ]);
    expect(await saved(files.overrides)).toMatchObject({ "cik:1": { address: "C5" }, "name:csl": { address: "A1" } });
  });

  test.each([
    ["a company that isn't in the queue", { key: "cik:404", answer: "A5", reason: "x" }],
    ["a subsector that doesn't exist", { key: "cik:1", answer: "Z9", reason: "x" }],
    ["a correction with no reason", { key: "cik:1", answer: "C5", reason: " " }],
    ["a name that would change the object itself", { key: "__proto__", answer: "A5", reason: "x" }],
    ["nothing", null],
  ])("refuses %s", async (_, body) => {
    const before = await readFile(files.overrides, "utf8");
    expect((await post(body)).status).toBe(400);
    expect(await readFile(files.overrides, "utf8")).toBe(before);
  });

  test("another website can't save anything", async () => {
    expect((await post({ key: "cik:1", answer: "A5", reason: "" }, { origin: "https://evil.example" })).status).toBe(403);
  });
});
