import type { DataMode, ResearchReport } from "./research";

export interface ProviderStatusItem {
  provider_id: string;
  provider_name: string;
  provider_kind: string;
  status: "healthy" | "degraded" | "unavailable" | "unconfigured";
  last_checked_at: string;
  last_success_at: string | null;
  last_error_code: string | null;
  last_error_message: string | null;
  terms_summary: string;
}

export interface ImportEventRecord {
  event_id: string;
  idempotency_key: string | null;
  document_version_id: string | null;
  company_id: string | null;
  provider: string | null;
  outcome: string;
  detail: string;
  created_at: string;
}

export interface SourceStatusResponse {
  overall_status: "ok" | "degraded";
  documents_total: number;
  synthetic_documents_count: number;
  genuine_documents_count: number;
  unknown_publication_time_count: number;
  providers: ProviderStatusItem[];
  recent_import_events: ImportEventRecord[];
}

export interface CompanySummary {
  company_id: string;
  legal_name: string;
  display_name: string;
  ticker: string | null;
  exchange: string | null;
  document_versions_count: number;
  facts_count: number;
  scopes: string[];
  has_synthetic_data: boolean;
  has_genuine_data: boolean;
}

export interface PermissionMatrix {
  retrieval: string;
  retention: string;
  excerpt_display: string;
  model_processing: string;
  public_export: string;
  notes?: string | null;
}

export interface DocumentVersionRecord {
  document_version_id: string;
  document_id: string;
  version_number: number;
  version_label: string;
  title: string;
  filing_type: string;
  company_id: string;
  reporting_scope: "Consolidated" | "Standalone" | "Other";
  period_label: string;
  period_start: string | null;
  period_end: string | null;
  published_at: string | null;
  publication_time_status: "known" | "unknown";
  observed_at: string;
  source_url: string | null;
  provider: string;
  usage_basis: string;
  attribution: string;
  is_synthetic: boolean;
  source_trust_tier: string;
  content_sha256: string;
  permissions: PermissionMatrix;
}

export interface ShieldDecisionSummary {
  decision_id: string;
  document_version_id: string;
  decision: string;
  reason_code: string;
  reason_detail: string;
  review_outcome: string;
  needed_corroboration: string | null;
  decided_at: string;
}

export interface CompanyDetailResponse {
  company_id: string;
  legal_name: string;
  display_name: string;
  ticker: string | null;
  exchange: string | null;
  cik: string | null;
  cin: string | null;
  documents: DocumentVersionRecord[];
  facts_count: number;
  shield_decisions?: ShieldDecisionSummary[];
  last_snapshot_at?: string | null;
}

export interface FactLocator {
  page: number;
  table: number;
  row: string;
  column: string;
  cell_id: string;
  excerpt: string;
  table_title?: string | null;
  section?: string | null;
}

export interface FinancialFactRecord {
  fact_id: string;
  document_version_id: string;
  company_id: string;
  metric_key: string;
  metric_label: string;
  reporting_scope: "Consolidated" | "Standalone" | "Other";
  period_label: string;
  period_start: string | null;
  period_end: string;
  value_decimal: string;
  currency: string;
  unit_scale: string;
  display_unit: string;
  is_hand_checked: boolean;
  excerpt_restricted: boolean;
  locator: FactLocator;
}

export interface PassageRecord {
  passage_id: string;
  document_version_id: string;
  company_id: string;
  section: string;
  page_number: number;
  paragraph_index: number;
  text_content: string;
  excerpt_restricted: boolean;
}

export interface FactDetailResponse {
  fact: FinancialFactRecord;
  document: DocumentVersionRecord;
  passages: PassageRecord[];
  data_mode: "DEMO DATA" | "GENUINE FILING";
}

export interface EvidenceQueryResponse {
  company_id: string | null;
  as_of: string | null;
  cutoff_mode: "replay" | "public";
  include_unknown_publication_time: boolean;
  excluded_unknown_publication_count: number;
  excluded_cutoff_count: number;
  items: {
    fact: FinancialFactRecord;
    document: DocumentVersionRecord;
    data_mode: "DEMO DATA" | "GENUINE FILING";
  }[];
  passages: PassageRecord[];
}

export interface ShieldDecisionRecord {
  decision_id: string;
  document_version_id: string;
  company_id: string;
  decision: "eligible" | "quarantined" | "rejected";
  reason_code: string;
  reason_detail: string;
  origin_group_id: string;
  injection_flags: string[];
  sentiment_polarity: "positive" | "negative" | "neutral";
  needed_corroboration: string | null;
  review_outcome: string;
  reviewed_by: string | null;
  review_notes: string | null;
  decided_at: string;
}

export interface ShieldMetricsResponse {
  total_decisions: number;
  eligible_count: number;
  quarantined_count: number;
  rejected_count: number;
  mistaken_quarantines_count: number;
  mistaken_acceptances_count: number;
  decisions: ShieldDecisionRecord[];
}

export interface VerificationCheckResult {
  check_name: string;
  passed: boolean;
  detail: string;
}

export interface VerificationDecisionRecord {
  decision_id: string;
  claim_id: string;
  company_id: string;
  status: "supported" | "rejected" | "insufficient_evidence" | "needs_review";
  checks: VerificationCheckResult[];
  failure_reasons: string[];
  decided_at: string;
}

export interface VerifierDecisionListResponse {
  total: number;
  supported_count: number;
  rejected_count: number;
  insufficient_evidence_count: number;
  mistaken_acceptances_count: number;
  mistaken_rejections_count: number;
  decisions: VerificationDecisionRecord[];
}

export interface GraphNode {
  node_id: string;
  node_type: string;
  company_id: string;
  label: string;
  metadata: Record<string, unknown>;
}

export interface GraphEdge {
  edge_id: string;
  from_node_id: string;
  edge_type: string;
  to_node_id: string;
  metadata: Record<string, unknown>;
}

export interface ClaimGraphResponse {
  claim_id: string;
  claim_node: GraphNode;
  nodes: GraphNode[];
  edges: GraphEdge[];
}

export interface GrowthCalculationResult {
  status: "computed" | "unavailable";
  formula_version: string;
  metric_key: string;
  previous_fact_id: string | null;
  current_fact_id: string | null;
  previous_period: string | null;
  current_period: string | null;
  previous_value: string | null;
  current_value: string | null;
  unit: string | null;
  percentage_change: string | null;
  unavailable_reason: string | null;
}

export interface AnalystArgument {
  role: "bull" | "bear" | "skeptic";
  status: "submitted" | "failed";
  stance_summary: string;
  argument: string;
  assumptions: string[];
  evidence_fact_ids: string[];
  evidence_passage_ids: string[];
  counterargument: string;
  open_questions: string[];
}

export interface OpenQuestion {
  question_id: string;
  question: string;
  status: "insufficient_evidence";
  reason: string;
  needed_evidence: string;
}

export interface VerifiedReportClaim {
  claim_id: string;
  candidate: {
    claim_type: string;
    company_id: string;
    as_of: string | null;
    cutoff_mode: "replay" | "public";
    statement: string;
    cited_fact_ids: string[];
    cited_passage_ids: string[];
    claimed_entity: string;
    claimed_reporting_scope: "Consolidated" | "Standalone";
    claimed_periods: string[];
    claimed_unit: string | null;
    claimed_value: string | null;
    formula_id: string | null;
  };
  verification: VerificationDecisionRecord;
}

export interface SourceSnapshot {
  bundle_id: string;
  company_id: string;
  as_of: string | null;
  cutoff_mode: "replay" | "public";
  reporting_scope: "Consolidated" | "Standalone" | "Other";
  eligible_document_ids: string[];
  independent_origin_count: number;
  excluded_quarantined_ids: string[];
  excluded_cutoff_count: number;
  excluded_unknown_publication_count: number;
  data_mode: DataMode;
}

export interface ModelExecutionMetadata {
  execution_mode: "fixture_only" | "authorized_live";
  provider_id: string;
  model_id: string;
  call_budget: number;
  calls_used: number;
  revisions_used: number;
  max_tokens: number;
  timeout_seconds: number;
}

export interface RunEventRecord {
  event_id: string;
  run_id: string;
  sequence: number;
  stage: string;
  status: "info" | "completed" | "paused" | "warning" | "failed";
  detail: string;
  created_at: string;
}

export interface ResearchRunSummary {
  run_id: string;
  company_id: string;
  question: string;
  as_of: string | null;
  cutoff_mode: "replay" | "public";
  reporting_scope: "Consolidated" | "Standalone" | "Other";
  status:
    | "running"
    | "paused"
    | "published"
    | "insufficient_evidence"
    | "failed";
  execution_mode: "fixture_only" | "authorized_live" | null;
  report_id: string | null;
  error_code: string | null;
  error_message: string | null;
  created_at: string;
  updated_at: string;
}

export interface ResearchReportRecord {
  report_id: string;
  run_id: string;
  company_id: string;
  version: string;
  question: string;
  data_mode: DataMode;
  execution_mode: "fixture_only" | "authorized_live";
  executive_summary: string;
  disagreement_summary: string;
  growth_calculation: GrowthCalculationResult;
  accepted_claims: VerifiedReportClaim[];
  open_questions: OpenQuestion[];
  arguments: AnalystArgument[];
  source_snapshot: SourceSnapshot;
  model_metadata: ModelExecutionMetadata;
  published_at: string;
}

export interface ResearchRunDetailResponse {
  run: ResearchRunSummary;
  source_snapshot: SourceSnapshot | null;
  growth_calculation: GrowthCalculationResult | null;
  model_metadata: ModelExecutionMetadata | null;
  arguments: AnalystArgument[];
  judge_synthesis: {
    executive_summary: string;
    disagreement_summary: string;
    open_questions: OpenQuestion[];
  } | null;
  events: RunEventRecord[];
  report: ResearchReportRecord | null;
  checkpoint_state: Record<string, unknown>;
}

export interface PriceObservationRecord {
  observation_id: string;
  company_id: string;
  trade_date: string;
  close_price: string;
  adjusted_close: string;
  currency: string;
  provider: string;
  usage_basis: string;
  attribution: string;
  is_synthetic: boolean;
  published_at: string;
  observed_at: string;
}

export interface QuantReceiptSuiteResponse {
  company_id: string;
  as_of: string | null;
  reporting_scope: "Consolidated" | "Standalone" | "Other";
  revenue_growth: GrowthCalculationResult;
  net_profit_growth: GrowthCalculationResult;
  margins: {
    status: "computed" | "unavailable";
    formula_version: string;
    margin_type: string;
    period_label: string | null;
    numerator_value: string | null;
    denominator_value: string | null;
    margin_pct: string | null;
    unavailable_reason: string | null;
  }[];
  price_return: {
    status: "computed" | "unavailable";
    formula_version: string;
    start_date: string | null;
    end_date: string | null;
    start_price: string | null;
    end_price: string | null;
    total_return_pct: string | null;
    observations_count: number;
    missing_day_gaps: number;
    unavailable_reason: string | null;
  };
  volatility: {
    status: "computed" | "unavailable";
    formula_version: string;
    observations_count: number;
    returns_count: number;
    annualization_factor: number;
    daily_volatility_pct: string | null;
    annualized_volatility_pct: string | null;
    unavailable_reason: string | null;
  };
  max_drawdown: {
    status: "computed" | "unavailable";
    formula_version: string;
    peak_date: string | null;
    peak_price: string | null;
    trough_date: string | null;
    trough_price: string | null;
    max_drawdown_pct: string | null;
    unavailable_reason: string | null;
  };
}

export interface ForecastEvaluateResponse {
  status: "completed" | "abstained";
  company_id: string;
  as_of: string | null;
  event_definition: string;
  spec: {
    event_id: string;
    horizon_steps: number;
    lookback_steps: number;
    threshold_return: string;
    min_train_samples: number;
    min_calibration_samples: number;
    min_eval_samples: number;
    abstention_margin: number;
  };
  total_eligible_observations: number;
  total_eligible_labels: number;
  folds: {
    fold_index: number;
    train_count: number;
    purge_gap_steps: number;
    calibration_count: number;
    eval_count: number;
    train_start_date: string;
    train_end_date: string;
    cal_start_date: string;
    cal_end_date: string;
    eval_start_date: string;
    eval_end_date: string;
  }[];
  baseline_model: {
    model_name: string;
    total_eval_samples: number;
    covered_samples: number;
    abstentions_count: number;
    coverage: number;
    brier_score: number | null;
    calibration_bins: {
      bin_label: string;
      count: number;
      avg_predicted_prob: number;
      empirical_frequency: number;
    }[];
  } | null;
  logistic_model: {
    model_name: string;
    total_eval_samples: number;
    covered_samples: number;
    abstentions_count: number;
    coverage: number;
    brier_score: number | null;
    calibration_bins: {
      bin_label: string;
      count: number;
      avg_predicted_prob: number;
      empirical_frequency: number;
    }[];
  } | null;
  latest_feature_date: string | null;
  predicted_probability: number | null;
  baseline_probability: number | null;
  prediction_abstained: boolean;
  abstention_reason: string | null;
  is_synthetic_data: boolean;
}

export interface PaperRiskResponse {
  mode: "PAPER SIMULATION";
  status: "computed" | "unavailable";
  scenario_id: string;
  scenario_name: string;
  as_of: string | null;
  total_capital_inr: string;
  gross_exposure_inr: string | null;
  gross_exposure_pct: string | null;
  cash_buffer_pct: string | null;
  sector_exposures_pct: Record<string, string>;
  violations: {
    rule: string;
    target: string;
    actual_value: string;
    limit_value: string;
    detail: string;
  }[];
  holding_results: {
    company_id: string;
    label: string;
    sector: string;
    notional_inr: string;
    weight_pct: string;
    applied_shock_pct: string;
    stressed_pnl_inr: string;
    stressed_value_inr: string;
    historical_volatility_pct: string | null;
    volatility_status: string;
  }[];
  total_stressed_pnl_inr: string | null;
  portfolio_stressed_return_pct: string | null;
  unavailable_reason: string | null;
}

export interface FactReviewRecord {
  review_id: string;
  fact_id: string;
  document_version_id: string;
  company_id: string;
  review_outcome: "confirmed_checked" | "rejected_candidate";
  expected_currency: string;
  expected_unit_scale: string;
  reviewed_by: string;
  review_notes: string;
  reviewed_at: string;
}

export interface FactReviewResponse {
  fact: FinancialFactRecord;
  review: FactReviewRecord;
}

export interface FeedItemRecord {
  item_id: string;
  kind: "import" | "shield" | "shock" | "run" | "fact_review";
  company_id: string | null;
  title: string;
  disposition: string;
  reason: string;
  sentiment_polarity: string | null;
  document_version_id: string | null;
  run_id: string | null;
  report_id: string | null;
  decision_id?: string | null;
  review_outcome?: string | null;
  needed_corroboration?: string | null;
  provider?: string | null;
  data_mode?: string | null;
  excerpt_preview?: string | null;
  occurred_at: string;
}

export interface FeedResponse {
  total: number;
  quarantined_count: number;
  items: FeedItemRecord[];
}

export interface VaultReportSummaryRecord {
  report_id: string;
  run_id: string;
  company_id: string;
  question: string;
  data_mode: DataMode;
  latest_version: number;
  versions_count: number;
  as_of: string | null;
  published_at: string;
}

export interface VaultSnapshotRecord {
  report_id: string;
  version: number;
  company_id: string;
  question: string;
  data_mode: DataMode;
  as_of: string | null;
  accepted_claims: VerifiedReportClaim[];
  growth_calculation: GrowthCalculationResult;
  source_document_ids: string[];
  published_at: string;
  initiating_event_id?: string | null;
}

export interface VaultCompareClaimChangeRecord {
  claim_key: string;
  status: "changed" | "added" | "withdrawn" | "unchanged";
  previous_claim_id: string | null;
  current_claim_id: string | null;
  previous_statement: string | null;
  current_statement: string | null;
  previous_value: string | null;
  current_value: string | null;
  unit: string | null;
  change_percentage_points: string | null;
}

export interface VaultCompareResponseRecord {
  report_id: string;
  company_id: string;
  question: string;
  data_mode: DataMode;
  from_version: number;
  to_version: number;
  available_versions: VaultSnapshotRecord[];
  left_snapshot: VaultSnapshotRecord | null;
  right_snapshot: VaultSnapshotRecord | null;
  initiating_event: {
    event_id: string;
    created_at: string;
    as_of: string;
    outcome: string;
    reason: string;
    new_version: number | null;
    corroborating_document_ids: string[];
  } | null;
  changed_claims: VaultCompareClaimChangeRecord[];
  unavailable_reason: string | null;
}

export function extractApiErrorMessage(
  data: unknown,
  fallback: string,
): string {
  if (!data || typeof data !== "object") return fallback;
  const obj = data as Record<string, unknown>;
  if (typeof obj.message === "string" && obj.message) return obj.message;
  if (typeof obj.unavailable_reason === "string" && obj.unavailable_reason) {
    return obj.unavailable_reason;
  }
  if (typeof obj.detail === "string" && obj.detail) return obj.detail;
  if (Array.isArray(obj.detail)) {
    const joined = obj.detail
      .map((entry) => {
        if (!entry || typeof entry !== "object") return "";
        const item = entry as { loc?: unknown[]; msg?: string };
        if (!item.msg) return "";
        const loc = Array.isArray(item.loc)
          ? `${item.loc.join(".")}: `
          : "";
        return `${loc}${item.msg}`;
      })
      .filter(Boolean)
      .join("; ");
    if (joined) return joined;
  }
  return fallback;
}

export class ApiClientError extends Error {
  status: number;
  errorCode: string | null;

  constructor(message: string, status: number, errorCode: string | null = null) {
    super(message);
    this.status = status;
    this.errorCode = errorCode;
  }
}

export async function clientApiFetch<T>(
  apiPath: string,
  body?: unknown,
): Promise<T> {
  const normalized = apiPath.replace(/^\/api\//, "");
  const response = await fetch(`/api/backend/${normalized}`, {
    method: body === undefined ? "GET" : "POST",
    cache: "no-store",
    headers:
      body === undefined ? undefined : { "Content-Type": "application/json" },
    body: body === undefined ? undefined : JSON.stringify(body),
  });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) {
    throw new ApiClientError(
      extractApiErrorMessage(data, `API returned HTTP ${response.status}.`),
      response.status,
      typeof (data as { error_code?: unknown }).error_code === "string"
        ? ((data as { error_code: string }).error_code)
        : null,
    );
  }
  return data as T;
}

export function mapApiReportToDeskReport(
  report: ResearchReportRecord,
  companyDisplayName: string,
  prevFactDetail: FactDetailResponse | null,
  currFactDetail: FactDetailResponse | null,
): ResearchReport {
  const g = report.growth_calculation;
  const primaryClaim = report.accepted_claims[0];
  const openQ = report.open_questions[0] ?? null;

  const doc = prevFactDetail?.document || currFactDetail?.document;
  const missingSourceFacts =
    g.status === "computed" && (!prevFactDetail || !currFactDetail);
  const hasSupported =
    g.status === "computed" &&
    g.previous_value !== null &&
    g.current_value !== null &&
    g.percentage_change !== null &&
    prevFactDetail !== null &&
    currFactDetail !== null;

  return {
    id: report.report_id,
    runId: report.run_id,
    companyId: report.company_id,
    version: report.version,
    mode: report.data_mode,
    executionMode: report.execution_mode,
    question: report.question,
    executiveSummary: report.executive_summary,
    disagreementSummary: report.disagreement_summary,
    claimCount: report.accepted_claims.length,
    sourceMissing: missingSourceFacts,
    document: {
      id: doc?.document_id ?? report.source_snapshot.eligible_document_ids[0] ?? report.report_id,
      version: doc?.version_label ?? "v1",
      title: doc?.title ?? "Research evidence snapshot",
      issuer: companyDisplayName,
      scope: report.source_snapshot.reporting_scope,
      publishedAt: doc?.published_at ?? report.published_at,
      observedAt: doc?.observed_at ?? report.published_at,
      usage: doc?.usage_basis ?? "Authorized Atlas source",
      sourceUrl: doc?.source_url ?? null,
      excerptRestricted:
        prevFactDetail?.fact.excerpt_restricted ||
        currFactDetail?.fact.excerpt_restricted ||
        false,
    },
    revenue: hasSupported
      ? {
          status: "supported",
          claimId: primaryClaim?.claim_id ?? `${report.report_id}-rev`,
          receipt: {
            id:
              primaryClaim?.verification.claim_id ??
              `${report.report_id}-receipt`,
            formulaVersion: g.formula_version,
            unit: g.unit || currFactDetail.fact.display_unit,
            previous: {
              id: prevFactDetail.fact.fact_id,
              column: prevFactDetail.fact.locator.column || prevFactDetail.fact.period_label,
              periodEnd: prevFactDetail.fact.period_end,
              value: Number(g.previous_value),
              excerptRestricted: prevFactDetail.fact.excerpt_restricted,
            },
            current: {
              id: currFactDetail.fact.fact_id,
              column: currFactDetail.fact.locator.column || currFactDetail.fact.period_label,
              periodEnd: currFactDetail.fact.period_end,
              value: Number(g.current_value),
              excerptRestricted: currFactDetail.fact.excerpt_restricted,
            },
            percentage: Number(g.percentage_change),
            locator: {
              page: currFactDetail.fact.locator.page,
              table: currFactDetail.fact.locator.table,
              row: currFactDetail.fact.locator.row,
            },
          },
        }
      : {
          status: "insufficient",
          claimId: primaryClaim?.claim_id ?? `${report.report_id}-rev`,
          referenceId: g.current_fact_id ?? g.previous_fact_id ?? report.report_id,
          reason: missingSourceFacts
            ? "Cited revenue calculation cells could not be retrieved from Evidence Store."
            : g.unavailable_reason ||
              "Comparable revenue cells could not be resolved from eligible pre-cutoff filings.",
        },
    profitability: openQ
      ? {
          claimId: openQ.question_id,
          question: openQ.question,
          status: "insufficient_evidence",
          reason: openQ.reason,
          neededEvidence: openQ.needed_evidence,
        }
      : null,
  };
}
