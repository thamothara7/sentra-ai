import { expect, test } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";

test("an amended filing, rumour and paper shock retain distinct outcomes after reload", async ({
  page,
  request,
}) => {
  // The seed supplies labelled filing versions. Give each browser run a fresh parent.
  const apiOrigin = process.env.SENTRA_API_ORIGIN || "http://127.0.0.1:8000";
  const response = await request.post(apiOrigin + "/api/research/runs", {
    data: {
      company_id: "company-a-synthetic",
      as_of: "2026-05-21",
      provider_mode: "fixture_only",
    },
  });
  expect(response.status(), await response.text()).toBe(201);
  const { report } = await response.json();
  await page.goto("/");
  await page.getByRole("link", { name: "ShockLab" }).click();
  await page.getByLabel("Published report").selectOption(report.report_id);
  await page.getByRole("button", { name: "Open", exact: true }).click();
  await expect(page).toHaveURL(new RegExp(report.report_id));
  await page.getByLabel("Research cutoff").fill("2026-06-06");
  const filings = page.getByLabel("Atlas document");
  const amendment = await filings
    .getByRole("option", { name: /Amended FY26/ })
    .getAttribute("value");
  expect(amendment).toBeTruthy();
  await filings.selectOption(amendment!);
  const submit = page.getByRole("button", { name: "Process event" });
  await submit.click();
  const history = page.getByRole("region", { name: "Event history" });
  await expect(history.getByRole("table").getByRole("cell")).toHaveText([
    "1000",
    "1000",
    "1200",
    "1150",
    "20.00",
    "15.00",
  ]);
  // A second click with identical inputs recovers the original event, including after v2 renders.
  await submit.click();
  await expect(page.getByRole("status")).toContainText("revised");
  await expect(history.locator("article")).toHaveCount(1);

  await page.getByLabel("Event type").selectOption("note");
  await page
    .getByLabel("Unverified information")
    .fill("An anonymous post claims a revenue restatement.");
  await submit.click();
  await expect(
    history.getByRole("heading", { name: /quarantined/ }),
  ).toBeVisible();
  await page.getByLabel("Event type").selectOption("scenario");
  await page
    .getByLabel("Scenario assumption")
    .fill("Assume a four percent decline after a hypothetical rate increase.");
  await page.getByLabel("Paper exposure").fill("250");
  await page.getByLabel("Assumed change").fill("-4");
  await submit.click();
  await expect(history.getByText(/Stress P&L ₹-10.00/)).toBeVisible();
  await page.reload();
  await expect(history.locator("article")).toHaveCount(3);
  await expect(history.getByText("PAPER SIMULATION")).toBeVisible();
  await expect(page.getByText("Submit against v2")).toBeVisible();
  await expect(page.locator("html")).toHaveJSProperty(
    "scrollWidth",
    page.viewportSize()!.width,
  );
  const { violations } = await new AxeBuilder({ page }).analyze();
  expect(violations.map((v) => v.id)).toEqual([]);
});
