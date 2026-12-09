import { expect, test, type Locator, type Page } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";

async function tabTo(page: Page, control: Locator) {
  for (let i = 0; i < 32; i++) {
    if (await control.evaluate((el) => el === document.activeElement)) return;
    await page.keyboard.press("Tab");
  }
  await expect(control).toBeFocused();
}

test("reader can verify both periods with a keyboard and return to the citation", async ({
  page,
  isMobile,
}, testInfo) => {
  await page.goto("/");
  await expect(
    page.getByRole("heading", { name: "Annual performance" }),
  ).toBeVisible();
  await expect(page.getByText("DEMO DATA", { exact: true })).toBeVisible();
  await page.screenshot({ path: testInfo.outputPath("report.png") });
  const citation = page.getByRole("button", {
    name: "View revenue growth evidence",
  });
  await tabTo(page, citation);
  await page.keyboard.press("Enter");
  const inspector = page.getByRole(isMobile ? "dialog" : "complementary", {
    name: "Evidence inspector",
  });
  await expect(
    inspector.getByRole("heading", { name: "Evidence inspector" }),
  ).toBeFocused();
  await expect(
    inspector.getByText("FY26 annual results · page 14, table 2"),
  ).toBeVisible();
  const table = inspector.getByRole("table");
  await expect(table.getByRole("columnheader")).toHaveText([
    "₹ crore",
    "FY25",
    "FY26",
  ]);
  await expect(table.getByRole("rowheader")).toHaveText("Revenue");
  await expect(table.getByRole("cell")).toHaveText(["1,000", "1,200"]);
  await expect(inspector.getByText("= 20%", { exact: true })).toBeVisible();
  await expect(page.locator("html")).toHaveJSProperty(
    "scrollWidth",
    page.viewportSize()!.width,
  );
  await page.screenshot({ path: testInfo.outputPath("inspector.png") });
  const { violations } = await new AxeBuilder({ page }).analyze();
  expect(violations.map((v) => v.id)).toEqual([]);
  await page.keyboard.press("Tab");
  await expect(
    inspector.getByRole("button", { name: "Close evidence inspector" }),
  ).toBeFocused();
  if (isMobile) {
    await page.keyboard.press("Shift+Tab");
    await expect(inspector.locator("summary")).toBeFocused();
    await page.keyboard.press("Tab");
    await expect(
      inspector.getByRole("button", { name: "Close evidence inspector" }),
    ).toBeFocused();
  }
  await page.keyboard.press("Tab");
  await expect(inspector.locator("summary")).toBeFocused();
  await page.keyboard.press("Enter");
  await expect(
    inspector.getByText("demo-a-revenue-fy26", { exact: false }),
  ).toBeVisible();
  await page.keyboard.press("Escape");
  await expect(citation).toBeFocused();
  await expect(page.getByText("Did profitability improve?")).toBeVisible();
});

test("selection enforces the observation cutoff and handles an incomplete citation", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByLabel("As-of date").fill("2026-05-20");
  await page.getByRole("button", { name: "Open report" }).click();
  await expect(
    page.getByRole("heading", { name: "No report at this cutoff" }),
  ).toBeVisible();
  await expect(page.getByText("20%", { exact: true })).toHaveCount(0);
  await page.getByLabel("Company", { exact: true }).selectOption("company-b");
  await page.getByLabel("As-of date").fill("2026-05-21");
  await page.getByRole("button", { name: "Open report" }).click();
  await page
    .getByRole("button", { name: "View revenue growth evidence" })
    .click();
  await expect(
    page.getByRole("heading", { name: "Source unavailable" }),
  ).toBeVisible();
  await expect(
    page.getByText("demo-b-revenue-table", { exact: true }),
  ).toBeVisible();
  await page.getByRole("button", { name: "Close evidence inspector" }).click();
  await expect(
    page.getByRole("button", { name: "View revenue growth evidence" }),
  ).toBeFocused();
  await page.reload();
  await expect(page.getByLabel("Company", { exact: true })).toHaveValue(
    "company-b",
  );
});

test("workspace navigation, search and theme controls", async ({
  page,
  isMobile,
}) => {
  await page.goto("/");
  if (isMobile) {
    await page
      .getByRole("button", { name: "Open workspace navigation" })
      .click();
    await page
      .getByRole("button", { name: "Annual revenue", exact: true })
      .click();
    await expect(page).toHaveURL(/#annual-revenue$/);
  } else {
    await page.getByRole("button", { name: "Collapse sidebar" }).click();
    await page.getByRole("button", { name: "Expand sidebar" }).click();
    const trigger = page.getByRole("button", {
      name: "Inspect citation",
      exact: true,
    });
    await trigger.click();
    await page
      .getByRole("button", { name: "Close evidence inspector" })
      .click();
    await expect(trigger).toBeFocused();
  }
  await page.keyboard.press("Control+k");
  const search = page.getByRole("textbox", { name: "Search destinations" });
  await search.fill("no such entry");
  await expect(page.getByText("No matching destinations.")).toBeVisible();
  await search.fill("question");
  await search.press("Enter");
  await expect(
    page.getByRole("region", { name: /open question/i }),
  ).toBeFocused();
  await page.getByRole("button", { name: "Switch color theme" }).click();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
  await page.reload();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "light");
  const { violations } = await new AxeBuilder({ page }).analyze();
  expect(violations.map((v) => v.id)).toEqual([]);
  await page.getByRole("button", { name: "Switch color theme" }).click();
  await expect(page.locator("html")).toHaveAttribute("data-theme", "dark");
});
