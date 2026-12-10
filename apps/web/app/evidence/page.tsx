import { backendOfflineMessage, serverApiFetch } from "@/lib/sentra-api-server";
import {
  type ClaimGraphResponse,
  type CompanySummary,
  type EvidenceQueryResponse,
  type ShieldMetricsResponse,
  type SourceStatusResponse,
  type VerifierDecisionListResponse,
} from "@/lib/sentra-api";
import { EvidenceClient } from "./evidence-client";

export const dynamic = "force-dynamic";

export default async function EvidencePage({
  searchParams,
}: {
  searchParams: Promise<{
    company?: string;
    asOf?: string;
    q?: string;
    scope?: string;
    cutoffMode?: string;
  }>;
}) {
  const { company, asOf, q, scope, cutoffMode } = await searchParams;
  let backendConnected = false;
  let backendError: string | null = null;
  let companies: CompanySummary[] = [];
  let evidence: EvidenceQueryResponse | null = null;
  let shieldMetrics: ShieldMetricsResponse | null = null;
  let verifierList: VerifierDecisionListResponse | null = null;
  let sourceStatus: SourceStatusResponse | null = null;
  let initialGraph: ClaimGraphResponse | null = null;

  const selectedCompany = company ?? "";
  const selectedAsOf = asOf ?? "";
  const selectedQuery = q ?? "";
  const selectedScope =
    scope === "Consolidated" || scope === "Standalone" || scope === "Other"
      ? scope
      : "";
  const selectedCutoffMode = cutoffMode === "public" ? "public" : "replay";

  let queryError: string | null = null;
  try {
    const compRes = await serverApiFetch<{ companies: CompanySummary[] }>(
      "/api/companies",
    );
    backendConnected = true;
    companies = compRes.companies;

    const query = new URLSearchParams();
    if (selectedCompany) query.set("company_id", selectedCompany);
    if (selectedAsOf) query.set("as_of", selectedAsOf);
    if (selectedQuery) query.set("q", selectedQuery);
    if (selectedScope) query.set("reporting_scope", selectedScope);
    if (cutoffMode === "public") query.set("cutoff_mode", "public");

    const [evOutcome, shRes, verRes, srcRes] = await Promise.all([
      serverApiFetch<EvidenceQueryResponse>(
        `/api/evidence${query.toString() ? "?" + query.toString() : ""}`,
      )
        .then((data) => ({ data, error: null as string | null }))
        .catch((err) => ({
          data: null as EvidenceQueryResponse | null,
          error: err instanceof Error ? err.message : "Evidence filter failed.",
        })),
      serverApiFetch<ShieldMetricsResponse>(
        `/api/shield/metrics${selectedCompany ? "?company_id=" + encodeURIComponent(selectedCompany) : ""}`,
      ).catch(() => null),
      serverApiFetch<VerifierDecisionListResponse>(
        `/api/verifier/decisions${selectedCompany ? "?company_id=" + encodeURIComponent(selectedCompany) : ""}`,
      ).catch(() => null),
      serverApiFetch<SourceStatusResponse>("/api/sources/status").catch(
        () => null,
      ),
    ]);
    evidence = evOutcome.data;
    queryError = evOutcome.error;
    shieldMetrics = shRes;
    verifierList = verRes;
    sourceStatus = srcRes;

    const firstClaim = verRes?.decisions[0]?.claim_id;
    if (firstClaim) {
      initialGraph = await serverApiFetch<ClaimGraphResponse>(
        `/api/graph/claims/${encodeURIComponent(firstClaim)}`,
      ).catch(() => null);
    }
  } catch (err) {
    backendConnected = false;
    backendError = backendOfflineMessage(err);
  }

  return (
    <EvidenceClient
      key={`${selectedCompany}/${selectedAsOf}/${selectedQuery}/${selectedScope}/${selectedCutoffMode}`}
      backendConnected={backendConnected}
      backendError={backendError || queryError}
      companies={companies}
      initialCompany={selectedCompany}
      initialAsOf={selectedAsOf}
      initialQuery={selectedQuery}
      initialScope={selectedScope}
      initialCutoffMode={selectedCutoffMode}
      initialEvidence={evidence}
      shieldMetrics={shieldMetrics}
      verifierList={verifierList}
      sourceStatus={sourceStatus}
      initialGraph={initialGraph}
    />
  );
}
