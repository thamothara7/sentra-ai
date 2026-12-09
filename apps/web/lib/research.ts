export interface SourceDocument {
  id: string;
  version: string;
  title: string;
  issuer: string;
  scope: "Consolidated";
  publishedAt: string;
  observedAt: string;
  usage: string;
}

export interface FinancialCell {
  id: string;
  column: string;
  periodEnd: string;
  value: number;
}

export interface GrowthReceipt {
  id: string;
  formulaVersion: string;
  unit: "₹ crore";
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
  companyId: string;
  version: string;
  mode: "DEMO DATA";
  document: SourceDocument;
  revenue: RevenueFinding;
  profitability: { claimId: string; status: "insufficient"; reason: string };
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
