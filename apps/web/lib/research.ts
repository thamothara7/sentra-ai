export type DataMode = "DEMO DATA" | "GENUINE FILING" | "MIXED";

export interface SourceDocument {
  id: string;
  version: string;
  title: string;
  issuer: string;
  scope: "Consolidated" | "Standalone" | "Other";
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

export interface OpenReportQuestion {
  claimId: string;
  question?: string;
  status: "insufficient_evidence";
  reason: string;
  neededEvidence?: string;
}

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
  claimCount?: number;
  sourceMissing?: boolean;
  document: SourceDocument;
  revenue: RevenueFinding;
  profitability?: OpenReportQuestion | null;
}

export const number = (value: number) => value.toLocaleString("en-IN");

export function dateLabel(date: string) {
  if (!date) return "Unknown";
  const parsed = new Date(date);
  if (Number.isNaN(parsed.valueOf())) return date;
  return new Intl.DateTimeFormat("en-GB", {
    day: "numeric",
    month: "short",
    year: "numeric",
    timeZone: "Asia/Kolkata",
  }).format(parsed);
}

export function timestampLabel(timestamp: string) {
  if (!timestamp) return "Unknown";
  const parsed = new Date(timestamp);
  if (Number.isNaN(parsed.valueOf())) return timestamp;
  return (
    new Intl.DateTimeFormat("en-GB", {
      day: "numeric",
      month: "short",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
      timeZone: "Asia/Kolkata",
    }).format(parsed) + " IST"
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
