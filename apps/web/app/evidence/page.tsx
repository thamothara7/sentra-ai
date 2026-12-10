import {
  serverApiFetch,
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
  searchParams: Promise<{ company?: string; asOf?: string }>;
}) {
  const { company, asOf } = await searchParams;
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

  try {
    const query = new URLSearchParams();
    if (selectedCompany) query.set("company_id", selectedCompany);
    if (selectedAsOf) query.set("as_of", selectedAsOf);

    const [compRes, evRes, shRes, verRes, srcRes] = await Promise.all([
      serverApiFetch<{ companies: CompanySummary[] }>("/api/companies"),
      serverApiFetch<EvidenceQueryResponse>(
        `/api/evidence${query.toString() ? "?" + query.toString() : ""}`,
      ),
      serverApiFetch<ShieldMetricsResponse>(
        `/api/shield/metrics${selectedCompany ? "?company_id=" + encodeURIComponent(selectedCompany) : ""}`,
      ),
      serverApiFetch<VerifierDecisionListResponse>(
        `/api/verifier/decisions${selectedCompany ? "?company_id=" + encodeURIComponent(selectedCompany) : ""}`,
      ),
      serverApiFetch<SourceStatusResponse>("/api/sources/status"),
    ]);
    backendConnected = true;
    companies = compRes.companies;
    evidence = evRes;
    shieldMetrics = shRes;
    verifierList = verRes;
    sourceStatus = srcRes;

    const firstClaim = verRes.decisions[0]?.claim_id;
    if (firstClaim) {
      initialGraph = await serverApiFetch<ClaimGraphResponse>(
        `/api/graph/claims/${encodeURIComponent(firstClaim)}`,
      ).catch(() => null);
    }
  } catch (err) {
    backendConnected = false;
    backendError =
      err instanceof Error ? err.message : "Backend API unavailable";
  }

  return (
    <EvidenceClient
      backendConnected={backendConnected}
      backendError={backendError}
      companies={companies}
      initialCompany={selectedCompany}
      initialAsOf={selectedAsOf}
      initialEvidence={evidence}
      shieldMetrics={shieldMetrics}
      verifierList={verifierList}
      sourceStatus={sourceStatus}
      initialGraph={initialGraph}
    />
  );
}
