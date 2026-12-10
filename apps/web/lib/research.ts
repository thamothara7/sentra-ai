export type DataMode = "DEMO DATA" | "GENUINE FILING" | "MIXED";

export interface SourceDocument {
  id: string;
  version: string;
  title: string;
  issuer: string;
  scope: "Consolidated" | "Standalone";
  publishedAt: string;
  observedAt: string;
  usage: string;
  sourceUrl?: string | null;
  excerptRestricted?: boolean;
}

export interface FinancialCell {
  id: string;
  column: string;
  periodEnd: string;
  value: number;
  excerptRestricted?: boolean;
}

export interface GrowthReceipt {
  id: string;
  formulaVersion: string;
  unit: string;
  previous: FinancialCell;
  current: FinancialCell;
  percentage: number;
  locator: { page: number; table: number; row: string };
}

export type RevenueFinding =
  | { status: "supported"; claimId: string; receipt: GrowthReceipt }
  | {
      status: "insufficient";
      claimId: string;
      referenceId: string;
      reason: string;
    };

export interface ResearchReport {
  id: string;
  runId?: string;
  companyId: string;
  version: string;
  mode: DataMode;
  executionMode?: "fixture_only" | "authorized_live";
  question?: string;
  executiveSummary?: string;
  disagreementSummary?: string;
  document: SourceDocument;
  revenue: RevenueFinding;
  profitability: {
    claimId: string;
    status: "insufficient";
    reason: string;
    neededEvidence?: string;
  };
}

export const number = (value: number) => value.toLocaleString("en-IN");

export function dateLabel(date: string) {
  return new Intl.DateTimeFormat("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: "Asia/Kolkata",
  }).format(new Date(date));
}

export function timestampLabel(timestamp: string) {
  return (
    new Intl.DateTimeFormat("en-GB", {
      day: "numeric",
      month: "short",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
      timeZone: "Asia/Kolkata",
    }).format(new Date(timestamp)) + " IST"
  );
}

export function todayIstDate(): string {
  return new Intl.DateTimeFormat("en-CA", {
    timeZone: "Asia/Kolkata",
    year: "numeric",
    month: "2-digit",
    day: "2-digit",
  }).format(new Date());
}
