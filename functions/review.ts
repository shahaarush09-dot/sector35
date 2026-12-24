import { randomUUID } from "node:crypto";
import { readFile, rename, writeFile } from "node:fs/promises";
import rules from "../config/placement_rules.json" with { type: "json" };

/**
 * Saves Aarush's answers on subsector placements into the project's config files.
 * Only the local dev server uses this. It must never be part of the hosted site.
 */

export interface ReviewFiles {
  queue: string;
  answers: string;
  overrides: string;
}
export interface ReviewDeps {
  files: ReviewFiles;
  today: () => string;
}
type Table = Record<string, unknown>;
type Item = { key: string; address: string | null; random: boolean };

const SETUP = "There is nothing to review yet. Run: uv run python -m s35.review";
const empty = (status: number) => new Response(null, { status, headers: { "cache-control": "no-store" } });

async function read<T>(path: string): Promise<T | null> {
  try {
    return JSON.parse(await readFile(path, "utf8")) as T;
  } catch (err) {
    if ((err as NodeJS.ErrnoException).code === "ENOENT") return null;
    throw err; // A damaged file must stop here, or the next save would wipe it
  }
}

/** Writes beside the file, then swaps it in, so a crash can't leave half a file. */
async function write(path: string, table: Table): Promise<void> {
  const draft = `${path}.${randomUUID()}.tmp`;
  await writeFile(draft, JSON.stringify(table, null, 2) + "\n");
  await rename(draft, path);
}

function parse(body: unknown, queue: Item[]): { item: Item; answer: string | null; reason: string } | null {
  if (typeof body !== "object" || body === null) return null;
  const { key, answer, reason } = body as Record<string, unknown>;
  const item = queue.find((one) => one.key === key);
  if (!item || typeof reason !== "string" || reason.length > 500) return null;
  if (answer !== null && !(typeof answer === "string" && Object.hasOwn(rules.names, answer))) return null;
  if (answer !== item.address && !reason.trim()) return null;
  return { item, answer, reason: reason.trim() };
}

let last: Promise<unknown> = Promise.resolve();

/** One save at a time. Each reads the whole file first, so two at once would lose an answer. */
function inTurn<T>(work: () => Promise<T>): Promise<T> {
  const mine = last.then(work, work);
  last = mine.catch(() => {});
  return mine;
}

export async function handleReview(req: Request, { files, today }: ReviewDeps): Promise<Response> {
  if (req.method !== "GET" && req.method !== "POST") return empty(405);
  const queue = await read<Item[]>(files.queue);
  if (!queue) return new Response(SETUP, { status: 404 });
  if (req.method === "GET") {
    const { _note, ...answers } = (await read<Table>(files.answers)) ?? {};
    return Response.json({ queue, answers }, { headers: { "cache-control": "no-store" } });
  }
  if (req.headers.get("origin") !== new URL(req.url).origin) return empty(403);
  const change = parse(await req.json().catch(() => null), queue);
  if (!change) return empty(400);
  const { item, answer, reason } = change;
  return inTurn(async () => {
    const answers = (await read<Table>(files.answers)) ?? {};
    const overrides = (await read<Table>(files.overrides)) ?? {};
    const date = today();
    if (answer !== item.address) overrides[item.key] = { address: answer, reason, date, by: "Aarush" };
    else if (item.key in answers) delete overrides[item.key];
    // The correction first: if the second write fails, the page still asks about this company.
    if (answer !== item.address || item.key in answers) await write(files.overrides, overrides);
    answers[item.key] = { shown: item.address, answer, random: item.random, date, by: "Aarush" };
    await write(files.answers, answers);
    return empty(204);
  });
}
