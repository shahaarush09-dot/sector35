import { execFileSync } from "node:child_process";
import { existsSync, mkdirSync, writeFileSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";
import { PAGES_HOST } from "../functions/headers.ts";

/** Brings the newest nightly data to this computer: public from GitHub Pages, private from Git. */

const ROOT = fileURLToPath(new URL("..", import.meta.url));
const ARCHIVE = join(ROOT, "private/sector35-data");
let failed = false;

async function step(name: string, work: () => Promise<string> | string): Promise<void> {
  try {
    console.log(`${name}: ${await work()}`);
  } catch (err) {
    failed = true;
    console.error(`${name}: FAILED. ${err instanceof Error ? err.message : "unknown error"}`);
  }
}

await step("public data", async () => {
  const base = `${PAGES_HOST}/sector35/v0`;
  const get = async (path: string) => {
    const res = await fetch(`${base}/${path}`, { cache: "no-store" });
    if (!res.ok) throw new Error(`GitHub Pages answered ${res.status} for ${path}`);
    return res.text();
  };
  const files = new Map([["manifest.json", await get("manifest.json")]]);
  const manifest = JSON.parse(files.get("manifest.json")!) as { run_date: string; sources: { id: string }[] };
  for (const { id } of manifest.sources) {
    if (!/^[a-z0-9_]+$/.test(id)) throw new Error("the manifest lists an odd source name");
    files.set(`sources/${id}.json`, await get(`sources/${id}.json`));
  }
  // Write only after everything arrived, so the page never mixes two nights.
  for (const [name, text] of files) {
    const target = join(ROOT, "data/public/v0", name);
    mkdirSync(dirname(target), { recursive: true });
    writeFileSync(target, text);
  }
  return `research through ${manifest.run_date}`;
});

await step("review list", () =>
  execFileSync("uv", ["run", "python", "-m", "s35.review"], { cwd: ROOT, encoding: "utf8", stdio: ["ignore", "pipe", "inherit"] }).trim(),
);

await step("private archive", () => {
  const git = (...cmd: string[]) => execFileSync("git", cmd, { cwd: ROOT, stdio: ["ignore", "ignore", "inherit"] });
  if (existsSync(join(ARCHIVE, ".git"))) git("-C", ARCHIVE, "pull", "--ff-only", "--quiet");
  else git("clone", "--quiet", "https://github.com/shahaarush09-dot/sector35-data.git", ARCHIVE);
  return "up to date";
});

await step("owner file", () =>
  execFileSync(
    "uv",
    ["run", "python", "-m", "s35.owner_export", "--archive", ARCHIVE, "--out", join(ROOT, "private/owner")],
    { cwd: ROOT, encoding: "utf8", stdio: ["ignore", "pipe", "inherit"] },
  ).trim(),
);

process.exit(failed ? 1 : 0);
