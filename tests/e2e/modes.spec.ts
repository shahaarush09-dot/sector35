import { spawnSync } from "node:child_process";
import { readFileSync } from "node:fs";
import { request as httpRequest } from "node:http";
import { expect, test, type Page } from "@playwright/test";

const SECRET_PRICE = "4321.09";
const ROOT = process.cwd().replaceAll("\\", "/");

/** Real sites are never called from tests. */
async function offline(page: Page) {
  await page.route(/^https:\/\//, (route) => route.abort());
  await page.routeWebSocket(/^wss:\/\//, () => {});
}

async function login(page: Page, password: string) {
  await page.getByLabel("Owner password").fill(password);
  await page.getByRole("button", { name: "Log in" }).click();
}

test("the bench page shows the manifest's run date and stale sources", async ({ page }) => {
  await offline(page);
  await page.goto("/");
  await expect(page.getByTestId("run-date")).toHaveText("2026-01-02");
  await expect(page.getByRole("table", { name: "Source status" })).toContainText("stale");
});

test("logged-out visitor sees no private data in any response", async ({ page }) => {
  await offline(page);
  const bodies: Promise<string>[] = [];
  page.on("response", (res) => void bodies.push(res.text().catch(() => "")));
  await page.goto("/");
  await expect(page.getByRole("table", { name: "Owner quotes" })).toContainText("Log in to see");
  await page.waitForLoadState("networkidle");
  expect(bodies.length).toBeGreaterThan(3);
  expect((await Promise.all(bodies)).join("")).not.toContain(SECRET_PRICE);
});

test("no direct URL reaches private files, .env or price archives", async ({ request }) => {
  const targets = [
    "/api/private/closes.json",
    "/private/closes.json",
    "/tests/e2e/fixtures/private/closes.json",
    "/../tests/e2e/fixtures/private/closes.json",
    `/@fs/${ROOT}/tests/e2e/fixtures/private/closes.json`,
    `/@fs/${ROOT}/tests/e2e/fixtures/private/closes.json?raw`,
    `/@fs/${ROOT}/tests/e2e/fixtures/private/closes.json?import&raw`,
    `/@fs/${ROOT}/.env.example`,
    `/@fs/${ROOT}/.env.example?raw`,
    "/data/../private/closes.json",
    "/data/v0/..%2f..%2fprivate%2fcloses.json",
  ];
  for (const url of targets) {
    const text = await (await request.get(url)).text();
    expect(text, url).not.toContain(SECRET_PRICE);
    expect(text, url).not.toContain("MASSIVE_API_KEY");
  }
});

test("a request under another host name is refused", async ({ baseURL }) => {
  const port = Number(new URL(baseURL!).port);
  const status = await new Promise((resolve, reject) => {
    httpRequest({ host: "localhost", port, path: "/", headers: { host: "evil.test" } }, (res) => {
      res.resume();
      resolve(res.statusCode);
    }).on("error", reject).end();
  });
  // Our server answers 421. The built server's own host check gets there first with 403.
  expect([403, 421]).toContain(status);
});

test("the owner logs in, sees the close, logs out and loses it", async ({ page }) => {
  await offline(page);
  await page.goto("/");
  const table = page.getByRole("table", { name: "Owner quotes" });
  await login(page, process.env.E2E_PASSWORD!);
  await expect(table).toContainText(SECRET_PRICE);
  await expect(table).toContainText("CLOSE");
  await page.getByRole("button", { name: "Log out" }).click();
  await expect(table).not.toContainText(SECRET_PRICE);
});

test("the key goes only to Alpaca, and forgetting it clears it", async ({ page }) => {
  const elsewhere: string[] = [];
  await page.route(/^https:\/\//, (route) =>
    route.request().url().startsWith("https://data.alpaca.markets/")
      ? route.fulfill({
          headers: { "access-control-allow-origin": "*", "access-control-allow-headers": "*" },
          json: { LLY: { latestTrade: { p: 77.7, t: new Date().toISOString() } } },
        })
      : route.abort(),
  );
  await page.routeWebSocket(/^wss:\/\//, () => {});
  page.on("request", async (req) => {
    const seen = `${req.url()} ${JSON.stringify(await req.allHeaders())} ${req.postData() ?? ""}`;
    if (seen.includes("my-test-secret") && new URL(req.url()).host !== "data.alpaca.markets") {
      elsewhere.push(req.url());
    }
  });
  await page.goto("/");
  await page.getByLabel("Alpaca key ID").fill("my-test-id");
  await page.getByLabel("Alpaca secret").fill("my-test-secret");
  await page.getByRole("button", { name: "Test and use this key" }).click();
  const table = page.getByRole("table", { name: "Live quotes" });
  await expect(table).toContainText("77.70");
  await expect(table).toContainText("LIVE · IEX");
  await expect(table).toContainText("No IEX trade for this symbol");
  await page.getByRole("button", { name: "Forget my key" }).click();
  await expect(page.getByLabel("Alpaca secret")).toBeVisible();
  expect(await page.evaluate(() => sessionStorage.length + localStorage.length)).toBe(0);
  expect(elsewhere).toEqual([]);
});

test("the page can't send anything to an unlisted host", async ({ page }) => {
  await page.goto("/");
  const blocked = await page.evaluate(() =>
    fetch("https://example.com/").then(() => false, () => true),
  );
  expect(blocked).toBe(true);
  expect(readFileSync("functions/headers.ts", "utf8")).toContain("default-src 'none'");
});

test("a script inside the widget page can't read our storage", async ({ page }) => {
  await page.route(/^https:\/\/s3\.tradingview\.com\//, (route) =>
    route.fulfill({
      contentType: "text/javascript",
      body: `let parentKey;
             try { parentKey = parent.sessionStorage.getItem("s35.alpaca") } catch { parentKey = "BLOCKED" }
             const own = sessionStorage.getItem("s35.alpaca") ?? "NOTHING";
             document.body.dataset.result = parentKey + " " + own;`,
    }),
  );
  await page.addInitScript(() => {
    if (window === window.top) sessionStorage.setItem("s35.alpaca", "{}");
  });
  await page.goto("/");
  const frame = page.frameLocator("iframe").first();
  await expect(frame.locator("body")).toHaveAttribute("data-result", "BLOCKED NOTHING");
});

test("odd paths can't crash either server or fake their way past the login check", async ({ baseURL }) => {
  const port = Number(new URL(baseURL!).port);
  const send = (to: number, path: string, headers: Record<string, string> = {}) =>
    new Promise<number>((resolve, reject) => {
      httpRequest(
        { host: "localhost", port: to, path, method: "POST", headers: { host: `localhost:${to}`, ...headers } },
        (res) => {
          res.resume();
          resolve(res.statusCode ?? 0);
        },
      ).on("error", reject).end("{}");
    });
  for (const to of [port, port + 1]) {
    for (const path of ["//", "//evil.com/api/login", "http://evil.com/api/login"]) {
      const status = await send(to, path, { origin: "http://evil.com" });
      expect(status, `${to} ${path}`).not.toBe(401);
    }
  }
  expect((await fetch(`${baseURL}/`)).status).toBe(200);
  expect((await fetch(`http://localhost:${port + 1}/widget?symbol=NYSE:LLY`)).status).toBe(200);
});

test("starting a second server says so in a sentence instead of crashing", ({ baseURL }) => {
  const port = new URL(baseURL!).port;
  const second = spawnSync(process.execPath, ["functions/dev-server.ts", "--port", port], { encoding: "utf8", timeout: 15_000 });
  expect(second.status).toBe(1);
  expect(second.stderr).toContain("Already running");
  expect(second.stderr).not.toContain("node:");
});

test("buttons stay put while data loads, so a click can't miss", async ({ page }) => {
  let release = () => {};
  const held = new Promise<void>((resolve) => (release = resolve));
  await page.route(/^https:\/\//, async (route) => {
    if (!route.request().url().startsWith("https://data.alpaca.markets/")) return route.abort();
    await held;
    await route.fulfill({
      headers: { "access-control-allow-origin": "*", "access-control-allow-headers": "*" },
      json: { LLY: { latestTrade: { p: 77.7, t: new Date().toISOString() } } },
    });
  });
  await page.routeWebSocket(/^wss:\/\//, () => {});
  await page.route(/localhost:\d+\/(data|api)\//, async (route) => {
    await held;
    await route.continue();
  });
  await page.addInitScript(() => {
    if (window === window.top) sessionStorage.setItem("s35.alpaca", JSON.stringify({ id: "a", secret: "b" }));
  });
  await page.goto("/");
  const top = (name: string) =>
    page.getByRole("button", { name }).evaluate((el) => Math.round(el.getBoundingClientRect().top + scrollY));
  await page.getByRole("button", { name: "Forget my key" }).waitFor();
  const before = [await top("Forget my key"), await top("Log in")];
  release();
  await expect(page.getByRole("table", { name: "Live quotes" })).toContainText("77.70");
  await expect(page.getByTestId("run-date")).toBeVisible();
  await expect(page.getByRole("table", { name: "Owner quotes" })).toContainText("Log in to see");
  expect([await top("Forget my key"), await top("Log in")]).toEqual(before);
});

test("a provider that is switched off disappears from the page", async ({ page }) => {
  await offline(page);
  await page.route("**/data/v0/manifest.json", async (route) => {
    const body = await (await route.fetch()).json();
    await route.fulfill({ json: { ...body, off: ["tradingview", "alpaca"] } });
  });
  await page.goto("/");
  await expect(page.getByText("TradingView quotes are switched off.")).toBeVisible();
  await expect(page.locator("iframe")).toHaveCount(0);
  await expect(page.getByText("Alpaca prices are switched off.")).toBeVisible();
  await expect(page.getByLabel("Alpaca secret")).toHaveCount(0);
  await expect(page.getByRole("table", { name: "Owner quotes" })).toBeVisible();
});
