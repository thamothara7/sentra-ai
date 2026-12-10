import type { ResearchReport } from "./research";

export const companies = [
  { id: "company-a", name: "Company A" },
  { id: "company-b", name: "Company B" },
] as const;

export const defaultSelection = {
  company: companies[0].id,
  date: "2026-05-21",
};
const stamp = "2026-05-21T09:00:00+05:30";

const annualResults: ResearchReport = {
  id: "demo-a-annual-v1",
  companyId: "company-a",
  version: "v1",
  mode: "DEMO DATA",
  document: {
    id: "demo-a-results",
    version: "v1",
    title: "FY26 annual results",
    issuer: "Company A",
    scope: "Consolidated",
    publishedAt: "2026-05-20T16:00:00+05:30",
    observedAt: stamp,
    usage: "Project-authored synthetic filing",
  },
  revenue: {
    status: "supported",
    claimId: "demo-a-revenue-growth",
    receipt: {
      id: "demo-a-growth-v1",
      formulaVersion: "revenue-growth/v1",
      unit: "₹ crore",
      previous: {
        id: "demo-a-revenue-fy25",
        column: "FY25",
        periodEnd: "2025-03-31",
        value: 1000,
      },
      current: {
        id: "demo-a-revenue-fy26",
        column: "FY26",
        periodEnd: "2026-03-31",
        value: 1200,
      },
      percentage: 20,
      locator: { page: 14, table: 2, row: "Revenue" },
    },
  },
  profitability: {
    claimId: "demo-a-profitability",
    status: "insufficient_evidence",
    reason:
      "The excerpt supplies revenue. Comparable expenses or profit margins are needed to establish whether profitability improved.",
  },
};

const missingSource: ResearchReport = {
  id: "demo-b-annual-v1",
  companyId: "company-b",
  version: "v1",
  mode: "DEMO DATA",
  document: {
    id: "demo-b-results",
    version: "v1",
    title: "FY26 results summary",
    issuer: "Company B",
    scope: "Consolidated",
    publishedAt: "2026-05-20T17:30:00+05:30",
    observedAt: stamp,
    usage: "Project-authored synthetic filing",
  },
  revenue: {
    status: "insufficient",
    claimId: "demo-b-revenue-growth",
    referenceId: "demo-b-revenue-table",
    reason:
      "The saved citation has no page or table locator. The underlying revenue cells are unavailable.",
  },
  profitability: {
    claimId: "demo-b-profitability",
    status: "insufficient_evidence",
    reason:
      "The available summary has no comparable expense or margin figures.",
  },
};

export function getDeskSelection(company: string, date: string) {
  const issuer = companies.find((item) => item.id === company);
  const day = new Date(date + "T00:00:00Z");
  if (
    !issuer ||
    !/^\d{4}-\d\d-\d\d$/.test(date) ||
    Number.isNaN(day.valueOf()) ||
    day.toISOString().slice(0, 10) !== date
  ) {
    return {
      error: "Choose a listed company and a valid as-of date.",
      report: null,
    };
  }
  const cutoff = Date.parse(date + "T23:59:59.999+05:30");
  const report = [annualResults, missingSource].find(
    (item) =>
      item.companyId === company &&
      Date.parse(item.document.publishedAt) <= cutoff &&
      Date.parse(item.document.observedAt) <= cutoff,
  );
  return { error: null, report: report ?? null };
}
