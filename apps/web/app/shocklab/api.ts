import "server-only";

export interface Receipt {
  previous_value: string | null;
  current_value: string | null;
  previous_period: string | null;
  current_period: string | null;
  unit: string | null;
  percentage_change: string | null;
  previous_fact_id: string | null;
  current_fact_id: string | null;
}
export interface Snapshot {
  version: number;
  company_id: string;
  question: string;
  as_of: string | null;
  data_mode: string;
  growth_calculation: Receipt;
  source_document_ids: string[];
  accepted_claims: { claim_id: string; candidate: { statement: string } }[];
}
export interface EventRecord {
  event_id: string;
  created_at: string;
  as_of: string;
  outcome: string;
  rerun_scope?: "affected_dependants" | "full_rerun_required" | "none";
  parent_version: number;
  new_version: number | null;
  reason: string;
  elapsed_ms: number;
  before: Receipt | null;
  after: Receipt | null;
  change_percentage_points: string | null;
  affected_claim_ids: string[];
  revised_claim_ids: string[];
  superseded_fact_ids?: string[];
  corroborating_document_ids: string[];
  shield_decision: {
    document_version_id: string;
    reason_code: string;
    decision: string;
  } | null;
  scenario: {
    scenario: {
      name: string;
      definition_note: string;
      market_shock_pct: string;
    };
  } | null;
  simulation: {
    mode: string;
    status: string;
    total_stressed_pnl_inr: string | null;
    unavailable_reason: string | null;
  } | null;
}
export interface Run {
  report_id: string | null;
  company_id: string;
  as_of: string | null;
}
export interface Filing {
  document_version_id: string;
  filing_type: string;
  provider: string;
  title: string;
  version_label: string;
}

export async function api<T>(path: string, body?: unknown): Promise<T> {
  const origin = (
    process.env.SENTRA_API_ORIGIN || "http://127.0.0.1:8000"
  ).replace(/\/$/, "");
  const headers = new Headers(
    body === undefined ? undefined : { "Content-Type": "application/json" },
  );
  const backendToken = process.env.SENTRA_BACKEND_ACCESS_TOKEN?.trim();
  if (backendToken) headers.set("Authorization", `Bearer ${backendToken}`);

  const response = await fetch(origin + path, {
    cache: "no-store",
    signal: AbortSignal.timeout(12000),
    method: body === undefined ? "GET" : "POST",
    headers,
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  if (!response.ok) {
    const error = (await response.json().catch(() => ({}))) as Record<
      string,
      unknown
    >;
    const detailArr = Array.isArray(error.detail)
      ? (error.detail as { loc?: unknown[]; msg?: string }[])
          .map((d) =>
            d.msg
              ? `${Array.isArray(d.loc) ? d.loc.join(".") + ": " : ""}${d.msg}`
              : "",
          )
          .filter(Boolean)
          .join("; ")
      : "";
    throw new Error(
      (typeof error.message === "string" && error.message) ||
        (typeof error.unavailable_reason === "string" &&
          error.unavailable_reason) ||
        (typeof error.detail === "string" && error.detail) ||
        detailArr ||
        `Backend returned HTTP ${response.status}.`,
    );
  }
  return response.json();
}
