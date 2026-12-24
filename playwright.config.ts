import { randomBytes } from "node:crypto";
import { mkdtempSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { defineConfig } from "@playwright/test";
import { hashPassword } from "./functions/auth.ts";

// Made fresh for each run and shared with the workers. It opens nothing but this test server.
process.env.E2E_PASSWORD ??= randomBytes(12).toString("hex");
process.env.E2E_HASH ??= await hashPassword(process.env.E2E_PASSWORD);
process.env.E2E_SECRET ??= randomBytes(48).toString("hex");

const server = (port: number, flags = "", before = "") => ({
  command: `${before}node functions/dev-server.ts --port ${port} ${flags}`,
  url: `http://localhost:${port}`,
  reuseExistingServer: false,
  env: {
    OWNER_PASSWORD_HASH: process.env.E2E_HASH!,
    SESSION_SECRET: process.env.E2E_SECRET!,
    S35_PRIVATE_DIR: "tests/e2e/fixtures/private",
    S35_PUBLIC_DIR: "tests/e2e/fixtures/public",
    S35_REVIEW_QUEUE: "tests/e2e/fixtures/review/queue.json",
    // Never the real config: these tests save answers.
    S35_REVIEW_DIR: mkdtempSync(join(tmpdir(), "s35-review-")),
  },
});

export default defineConfig({
  testDir: "tests/e2e",
  timeout: 20_000,
  fullyParallel: true,
  // The computer's own Chrome, so there's no browser download.
  use: { channel: "chrome", trace: "retain-on-failure" },
  projects: [
    { name: "dev", use: { baseURL: "http://localhost:5199" } },
    { name: "built", use: { baseURL: "http://localhost:5196" } },
  ],
  webServer: [
    server(5199),
    // Always a fresh build, so these tests can never pass on old code.
    server(5196, "--built", "npx vite build site && "),
  ],
});
