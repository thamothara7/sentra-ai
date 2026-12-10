import { todayIstDate } from "@/lib/research";
import { backendOfflineMessage, serverApiFetch } from "@/lib/sentra-api-server";
import {
  type CompanySummary,
  type ResearchRunDetailResponse,
  type ResearchRunSummary,
} from "@/lib/sentra-api";
import { CouncilClient } from "./council-client";

export const dynamic = "force-dynamic";

export default async function CouncilPage({
  searchParams,
}: {
  searchParams: Promise<{ run?: string; company?: string }>;
}) {
  const { run: selectedRunId, company: selectedCompany } = await searchParams;
  let backendConnected = false;
  let backendError: string | null = null;
  let companies: CompanySummary[] = [];
  let runs: ResearchRunSummary[] = [];
  let initialDetail: ResearchRunDetailResponse | null = null;

  try {
    const [compRes, runsRes] = await Promise.all([
      serverApiFetch<{ companies: CompanySummary[] }>("/api/companies"),
      serverApiFetch<{ runs: ResearchRunSummary[] }>("/api/research/runs"),
    ]);
    backendConnected = true;
    companies = compRes.companies;
    runs = runsRes.runs;
    const companyMatchingRun = selectedCompany
      ? runs.find((r) => r.company_id === selectedCompany)?.run_id
      : undefined;
    const targetId = selectedRunId || companyMatchingRun || runs[0]?.run_id;
    if (targetId) {
      initialDetail = await serverApiFetch<ResearchRunDetailResponse>(
        `/api/research/runs/${encodeURIComponent(targetId)}`,
      ).catch(() => null);
    }
  } catch (err) {
    backendConnected = false;
    backendError = backendOfflineMessage(err);
  }

  return (
    <CouncilClient
      key={`${initialDetail?.run.run_id ?? "empty"}/${selectedCompany ?? ""}`}
      backendConnected={backendConnected}
      backendError={backendError}
      companies={companies}
      runs={runs}
      initialCompany={selectedCompany ?? ""}
      initialDetail={initialDetail}
      defaultDate={todayIstDate()}
    />
  );
}
