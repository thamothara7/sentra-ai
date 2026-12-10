import { expect, test } from "@playwright/test";
import AxeBuilder from "@axe-core/playwright";

test("full-stack journey: company selection, SSE report creation with Last-Event-ID reconnect, citations, Council/Evidence/Forecast/Risk, and ShockLab comparison", async ({
  page,
  isMobile,
}, testInfo) => {
  await page.goto("/");

  // 1. Data vintage and unconfigured provider visibility
  const vintageBar = page.getByLabel("Data vintage and provider status");
  await expect(vintageBar).toContainText("Atlas:");
  await expect(vintageBar).toContainText("sec-edgar: unconfigured");
  await expect(vintageBar).toContainText("model-provider: unconfigured");

  // 2. Company & date selection
  await page.getByLabel("Company", { exact: true }).selectOption("company-a-synthetic");
  await page.getByLabel("As-of date").fill("2026-05-21");
  await page.getByRole("button", { name: "Open report" }).click();
  await expect(page.getByRole("heading", { name: "Annual performance" })).toBeVisible();

  // 3. Report creation driven by persisted SSE events + dropped-stream Last-Event-ID reconnect
  const sseRunRequests: { attempt: number; lastEventId: string | undefined }[] = [];
  await page.route("**/api/backend/research/runs/*/events", async (route) => {
    const attempt = sseRunRequests.length + 1;
    const lastEventId = route.request().headers()["last-event-id"];
    sseRunRequests.push({ attempt, lastEventId });

    if (attempt === 1) {
      // Simulate a dropped stream after delivering persisted event #2 without run_complete
      await route.fulfill({
        status: 200,
        headers: {
          "content-type": "text/event-stream; charset=utf-8",
          "cache-control": "no-cache",
        },
        body:
          "id: 2\nevent: run_event\ndata: " +
          JSON.stringify({
            event_id: "revt-partial-2",
            run_id: "stream-drop-test",
            sequence: 2,
            stage: "lens_bundle_built",
            status: "completed",
            detail: "Scoped eligible synthetic document before simulated drop",
            created_at: new Date().toISOString(),
          }) +
          "\n\n",
      });
      return;
    }

    await route.continue();
  });

  await page.getByText("Create live Council report (SSE)").click();
  await page
    .getByLabel("Research question")
    .fill(
      `How did consolidated revenue change (${testInfo.project.name}-${Date.now()})?`,
    );
  await page.getByLabel("Provider mode").selectOption("fixture_only");
  await page.getByRole("button", { name: "Start Council run" }).click();

  await expect.poll(() => sseRunRequests.length).toBeGreaterThanOrEqual(2);
  expect(sseRunRequests[0].lastEventId).toBe("1");
  expect(sseRunRequests[1].lastEventId).toBe("2");

  // Wait for durable report navigation (?runId=...)
  await expect(page).toHaveURL(/runId=run-[a-f0-9]+/);
  const url = new URL(page.url());
  const createdRunId = url.searchParams.get("runId");
  expect(createdRunId).toBeTruthy();

  await expect(page.getByText("20%", { exact: true })).toBeVisible();
  await expect(
    page.getByText("Revenue grew from ₹1,000 crore to ₹1,200 crore."),
  ).toBeVisible();
  await expect(page.getByText("Did profitability improve?")).toBeVisible();

  await page.getByRole("button", { name: "Plain language" }).click();
  await expect(page.getByText(/Plain-language guide:/i)).toBeVisible();
  await expect(page.getByText("20%", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: "Detailed IDs" }).click();
  await expect(page.getByText(/pct_growth_v1/i).first()).toBeVisible();
  await page.getByRole("button", { name: "Standard" }).click();
  await page.getByRole("button", { name: "தமிழ்" }).click();
  await expect(page.getByText(/தமிழ் விளக்கம்:/)).toBeVisible();
  await expect(page.getByText("20%", { exact: true })).toBeVisible();
  await page.getByRole("button", { name: /தமிழ் \(EN fallback\)/ }).click();

  // 4. Citation inspection backed by live /api/evidence/{fact_id}
  const citationBtn = page.getByRole("button", {
    name: "View revenue growth evidence",
  });
  await citationBtn.click();
  const inspector = page.getByRole(isMobile ? "dialog" : "complementary", {
    name: "Evidence inspector",
  });
  await expect(
    inspector.getByRole("heading", { name: "Evidence inspector" }),
  ).toBeFocused();
  await expect(inspector.getByText("= 20%", { exact: true })).toBeVisible();
  await inspector.locator("summary", { hasText: "Cell references" }).click();
  await expect(
    inspector.getByText("demo-a-results-v1-13632922afbe:fact:2", { exact: false }),
  ).toBeVisible();
  await expect(inspector.getByText("2026-03-31")).toBeVisible();
  const deskAxe = await new AxeBuilder({ page }).analyze();
  expect(deskAxe.violations.map((v) => v.id)).toEqual([]);
  await inspector.getByRole("button", { name: "Close evidence inspector" }).click();
  await expect(citationBtn).toBeFocused();

  // 5. Inspect Council view + explicit unconfigured live_required error path
  await page.getByRole("link", { name: /View synthesis & arguments/i }).click();
  await expect(page).toHaveURL(new RegExp(`/council\\?run=${createdRunId}`));
  await expect(page.getByRole("heading", { name: "AI Council" })).toBeVisible();
  await expect(page.getByText(/BULL · submitted/i)).toBeVisible();
  await expect(page.getByText(/BEAR · submitted/i)).toBeVisible();
  await expect(page.getByText(/SKEPTIC · submitted/i)).toBeVisible();
  await expect(
    page.getByRole("list", { name: "Persisted run events" }),
  ).toContainText("report_published");

  // Confirm live_required without model credentials fails explicitly without publishing
  await page.getByLabel("Provider", { exact: true }).selectOption("live_required");
  await page
    .getByLabel("Question", { exact: true })
    .fill(`Unconfigured live check (${testInfo.project.name}-${Date.now()})`);
  await page.getByRole("button", { name: "Start Council run" }).click();
  await expect(
    page.locator("[role='alert'].alert-box.error"),
  ).toContainText("SENTRA_MODEL_BASE_URL");
  await expect(page.locator("html")).toHaveJSProperty(
    "scrollWidth",
    page.viewportSize()!.width,
  );
  const councilAxe = await new AxeBuilder({ page }).analyze();
  expect(councilAxe.violations.map((v) => v.id)).toEqual([]);

  // 6. Inspect Evidence & Graph + Provider Health
  await page.goto("/evidence?company=company-a-synthetic");
  await expect(
    page.getByRole("heading", { name: "Evidence Explorer & Graph" }),
  ).toBeVisible();
  await expect(page.getByText("Structured facts")).toBeVisible();
  await expect(page.getByText("DERIVED_FROM").first()).toBeVisible();
  await expect(page.getByText("sec-edgar").first()).toBeVisible();
  if (isMobile) {
    const facts = page.getByRole("region", { name: "Structured facts table" });
    expect(await facts.evaluate((element) => element.scrollWidth)).toBeGreaterThan(
      await facts.evaluate((element) => element.clientWidth),
    );
    await facts.focus();
    await page.keyboard.press("ArrowRight");
    await expect.poll(() => facts.evaluate((element) => element.scrollLeft)).toBeGreaterThan(0);
  }
  await expect(page.locator("html")).toHaveJSProperty(
    "scrollWidth",
    page.viewportSize()!.width,
  );
  const evAxe = await new AxeBuilder({ page }).analyze();
  expect(evAxe.violations.map((v) => v.id)).toEqual([]);

  // Open fact review drawer cleanly, verify unit-aware audit fields, and submit through the colon-id proxy
  await page.getByRole("button", { name: "Review cell" }).first().click();
  await expect(page.getByRole("button", { name: "Save cell audit" })).toBeVisible();
  await page.locator("#fr-outcome").selectOption("confirmed_checked");
  await page
    .getByLabel("Verification notes")
    .fill("Verified cell locator and INR crore units in E2E test.");
  await page.getByRole("button", { name: "Save cell audit" }).click();
  await expect(page.getByRole("status").filter({ hasText: "Recorded confirmed_checked" })).toBeVisible();

  await page.goto("/overview");
  await expect(page.getByRole("heading", { name: "Workspace Overview" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Recent research runs" })).toContainText(
    "company-a-synthetic",
  );
  await expect(page.locator("html")).toHaveJSProperty(
    "scrollWidth",
    page.viewportSize()!.width,
  );
  const ovAxe = await new AxeBuilder({ page }).analyze();
  expect(ovAxe.violations.map((v) => v.id)).toEqual([]);

  await page.goto("/companies");
  await expect(page.getByRole("heading", { name: "Company Workspaces" })).toBeVisible();
  await expect(page.getByRole("link", { name: "Open workspace" }).first()).toBeVisible();
  await expect(page.locator("html")).toHaveJSProperty(
    "scrollWidth",
    page.viewportSize()!.width,
  );
  const companiesAxe = await new AxeBuilder({ page }).analyze();
  expect(companiesAxe.violations.map((v) => v.id)).toEqual([]);

  await page.goto("/companies/company-a-synthetic");
  await expect(page.getByRole("region", { name: "Company filings table" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Company dated metrics table" })).toBeVisible();
  await expect(page.locator("html")).toHaveJSProperty(
    "scrollWidth",
    page.viewportSize()!.width,
  );
  const companyDetailAxe = await new AxeBuilder({ page }).analyze();
  expect(companyDetailAxe.violations.map((v) => v.id)).toEqual([]);

  await page.goto("/feed");
  await expect(page.getByRole("heading", { name: "Intelligence Feed" })).toBeVisible();
  await expect(page.getByRole("region", { name: "Intelligence feed table" })).toBeVisible();
  await expect(page.locator("html")).toHaveJSProperty(
    "scrollWidth",
    page.viewportSize()!.width,
  );
  const feedAxe = await new AxeBuilder({ page }).analyze();
  expect(feedAxe.violations.map((v) => v.id)).toEqual([]);

  await page.goto("/feed?quarantinedOnly=true");
  await expect(page.getByRole("heading", { name: "Intelligence Feed" })).toBeVisible();
  await expect(page.locator("html")).toHaveJSProperty(
    "scrollWidth",
    page.viewportSize()!.width,
  );
  const quarantineAxe = await new AxeBuilder({ page }).analyze();
  expect(quarantineAxe.violations.map((v) => v.id)).toEqual([]);

  const reviewLinks = page.getByRole("link", { name: "Review" });
  await expect(reviewLinks.first()).toBeVisible();
  await reviewLinks.first().click();
  await expect(page.getByText("Decision reason:")).toBeVisible();
  await expect(page.getByRole("link", { name: "Return to filtered feed" })).toBeVisible();
  await page.getByRole("link", { name: "Return to filtered feed" }).click();
  await expect(page).toHaveURL(/\/feed\?quarantinedOnly=true/);

  await page.goto("/settings");
  await expect(page.getByRole("heading", { name: "Workspace Settings" })).toBeVisible();
  await page.getByRole("button", { name: "Save preferences" }).click();
  await expect(page.getByText(/Preferences saved/i)).toBeVisible();
  await page.getByRole("button", { name: "Reset defaults" }).click();
  await expect(page.getByText(/Restored default settings/i)).toBeVisible();
  await expect(page.getByText("SENTRA_API_ORIGIN")).toBeVisible();
  await expect(page.locator("html")).toHaveJSProperty(
    "scrollWidth",
    page.viewportSize()!.width,
  );
  const settingsAxe = await new AxeBuilder({ page }).analyze();
  expect(settingsAxe.violations.map((v) => v.id)).toEqual([]);

  await page.goto("/bench");
  await expect(page.getByRole("heading", { name: "SentraBench", exact: true })).toBeVisible();
  await expect(page.getByText("17 of 17 cases passed")).toBeVisible();
  await expect(page.getByRole("region", { name: "Benchmark case results table" })).toContainText("growth-supported");
  const benchAxe = await new AxeBuilder({ page }).analyze();
  expect(benchAxe.violations.map((v) => v.id)).toEqual([]);

  // 7. Inspect Forecast Research (load synthetic prices + verify calibration & Brier)
  await page.goto("/forecast");
  await expect(
    page.getByRole("heading", { name: "Forecast Research" }),
  ).toBeVisible();
  await page.getByRole("button", { name: /Load synthetic prices/i }).click();
  await expect(page.getByText("Forecast status: completed")).toBeVisible();
  await expect(
    page.getByRole("table", { name: /Platt-calibrated logistic reliability bins/i }),
  ).toBeVisible();
  await expect(page.locator("html")).toHaveJSProperty(
    "scrollWidth",
    page.viewportSize()!.width,
  );
  const fcAxe = await new AxeBuilder({ page }).analyze();
  expect(fcAxe.violations.map((v) => v.id)).toEqual([]);

  // 8. Inspect Risk Laboratory (PAPER SIMULATION)
  await page.goto("/risk");
  await expect(
    page.getByRole("heading", { name: "Risk Laboratory" }),
  ).toBeVisible();
  await expect(page.getByText("PAPER SIMULATION").first()).toBeVisible();
  await page.getByRole("button", { name: "Simulate stress" }).click();
  await expect(page.getByText("₹-35.00").first()).toBeVisible();
  await expect(page.getByText("max_single_position_pct")).toBeVisible();
  await expect(page.locator("html")).toHaveJSProperty(
    "scrollWidth",
    page.viewportSize()!.width,
  );
  const riskAxe = await new AxeBuilder({ page }).analyze();
  expect(riskAxe.violations.map((v) => v.id)).toEqual([]);

  // 9. Submit ShockLab amendment on the newly created report & compare versions
  await page.goto(`/?company=company-a-synthetic&date=2026-05-21&runId=${createdRunId}`);
  await page.getByRole("link", { name: /Compare versions/i }).click();
  await expect(page).toHaveURL(/\/shocklab\?report=rpt-/);

  await page.getByLabel("Research cutoff").fill("2026-06-06");
  const filings = page.getByLabel("Atlas document");
  const amendment = await filings
    .getByRole("option", { name: /Amended FY26/ })
    .getAttribute("value");
  expect(amendment).toBeTruthy();
  await filings.selectOption(amendment!);
  await page.getByRole("button", { name: "Process event" }).click();

  const history = page.getByRole("region", { name: "Event history" });
  await expect(history.getByRole("table").getByRole("cell")).toHaveText([
    "1000",
    "1000",
    "1200",
    "1150",
    "20.00",
    "15.00",
  ]);
  await expect(history.getByText("Rerun scope: affected_dependants")).toBeVisible();
  await expect(page.getByText("Submit against v2")).toBeVisible();
  await expect(page.locator("html")).toHaveJSProperty(
    "scrollWidth",
    page.viewportSize()!.width,
  );
  const shockAxe = await new AxeBuilder({ page }).analyze();
  expect(shockAxe.violations.map((v) => v.id)).toEqual([]);

  // 10. Verify Research Vault v1 vs v2 version diff
  const shockUrl = new URL(page.url());
  const reportId = shockUrl.searchParams.get("report");
  expect(reportId).toBeTruthy();
  await page.goto(`/vault?report=${encodeURIComponent(reportId!)}&from=1&to=2`);
  await expect(page.getByRole("heading", { name: "Research Vault" })).toBeVisible();
  await expect(page.getByText(/Net difference: -5(\.00)? percentage points/)).toBeVisible();
  await expect(
    page.getByRole("heading", { name: "Calculation receipts across versions" }),
  ).toBeVisible();
  await expect(page.locator("html")).toHaveJSProperty(
    "scrollWidth",
    page.viewportSize()!.width,
  );
  const vaultAxe = await new AxeBuilder({ page }).analyze();
  expect(vaultAxe.violations.map((v) => v.id)).toEqual([]);
});
