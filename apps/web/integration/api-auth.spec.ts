import { expect, test } from "@playwright/test";

test("server-side backend proxy forwards the configured API token", async ({ page }) => {
  const response = await page.goto("/api/backend/companies");

  expect(response?.status()).toBe(200);
  await expect(page.locator("body")).toContainText('"companies"');
});

test("server-rendered workspace can read from the protected API", async ({ page }) => {
  await page.goto("/companies");

  await expect(page.getByRole("heading", { name: "Company Workspaces" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Open workspace" }).first()).toBeVisible();
});

test("ShockLab server actions can read from the protected API", async ({ page }) => {
  await page.goto("/shocklab");

  await expect(page.getByRole("heading", { name: "Market Shock Lab" })).toBeVisible();
  await expect(page.getByRole("heading", { name: "Report versions" })).toBeVisible();
  await expect(
    page.getByRole("region", { name: "Event history" }).getByText("No events recorded for this report."),
  ).toBeVisible();
});
