import { expect, test } from "@playwright/test";

test.beforeEach(({ page }) => page.route(/^https:\/\//, (route) => route.abort()));

test("Data Health counts, changes and missing names match the published tables", async ({ page }) => {
  await page.goto("/health");
  await expect(page.getByTestId("placed")).toHaveText("3"); // The one that left isn't counted
  await expect(page.getByText("1 was taken out by hand, because healthcare isn't its main business.")).toBeVisible();
  const subsectors = page.getByRole("table", { name: "Companies by subsector" });
  await expect(subsectors.getByRole("row", { name: /^A5/ })).toContainText("Clinical-stage biotech21Thin");
  await expect(subsectors.getByRole("row", { name: /^G3/ })).toContainText("Empty");
  await expect(page.getByTestId("checked")).toHaveText("Claude checked 1 of them and Aarush checked 1. 1 hasn't been checked, so its subsector isn't final.");
  await expect(page.getByRole("heading", { name: "Added (1)" })).toBeVisible();
  await expect(page.getByText("Test New (TSTC), 2026-01-01, not checked yet")).toBeVisible();
  await expect(page.getByRole("heading", { name: "Left the market (1)" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Being bought now (1)" })).toBeVisible();
  await expect(page.getByRole("link", { name: "$23.50 in cash per share" })).toHaveAttribute("href", "https://www.sec.gov/deal");
  await expect(page.getByTestId("unexplained")).toHaveText("1 with no reason.");
  await expect(page.getByText("Test Mystery")).toBeVisible();
});

test("without data, Data Health says so and shows no zeros", async ({ page }) => {
  await page.route("**/data/v0/**", (route) => route.fulfill({ status: 404 }));
  await page.goto("/health");
  await expect(page.getByText("The company list hasn't been published yet.")).toBeVisible();
  await expect(page.getByTestId("placed")).toHaveCount(0);
});

test("a review answer is saved and still there after a reload", async ({ page }) => {
  await page.goto("/review");
  await expect(page.getByRole("heading", { name: "Test Waiting (TSTE)" })).toBeFocused();
  await expect(page.getByTestId("left")).toHaveText("1 with no subsector and 1 other are waiting for a check.");
  await expect(page.getByText("This is from general knowledge, not a filing")).toBeVisible();
  await page.getByLabel("Why").fill("Read its annual report");
  await page.getByRole("button", { name: "Save" }).click();
  await expect(page.getByRole("status")).toHaveText("Saved Test Waiting as B3 CDMOs.");
  await page.getByRole("button", { name: "Right" }).click();
  await expect(page.getByTestId("score")).toContainText("right 1 of 1 times");
  await page.reload();
  await expect(page.getByText("Every one has an answer.")).toBeVisible();
});

test("an address that doesn't exist says so", async ({ page }) => {
  await page.goto("/nothing");
  await expect(page.getByRole("heading", { name: "There is no page here" })).toBeVisible();
});

test("the pages fit a phone without scrolling sideways", async ({ page }) => {
  await page.setViewportSize({ width: 375, height: 800 });
  for (const path of ["/health", "/review"]) {
    await page.goto(path);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    await page.waitForLoadState("networkidle");
    expect(await page.evaluate(() => document.documentElement.scrollWidth)).toBeLessThanOrEqual(375);
  }
});
