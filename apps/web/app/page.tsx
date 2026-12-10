import { ResearchDesk } from "@/components/research-desk";
import {
  companies as fixtureCompanies,
  defaultSelection,
  getDeskSelection,
} from "@/lib/fixture-provider";
import { todayIstDate, type ResearchReport } from "@/lib/research";
import { backendOfflineMessage, serverApiFetch } from "@/lib/sentra-api-server";
import {
  mapApiReportToDeskReport,
  type CompanySummary,
  type FactDetailResponse,
  type ResearchRunDetailResponse,
  type ResearchRunSummary,
  type SourceStatusResponse,
} from "@/lib/sentra-api";

export const dynamic = "force-dynamic";

type Query = Record<string, string | string[] | undefined>;

function isValidIsoDate(value: string): boolean {
  if (!/^\d{4}-\d\d-\d\d$/.test(value)) return false;
  const day = new Date(value + "T00:00:00Z");
  return !Number.isNaN(day.valueOf()) && day.toISOString().slice(0, 10) === value;
}

export default async function Page({
  searchParams,
}: {
  searchParams: Promise<Query>;
}) {
  const query = await searchParams;
  const rawCompany = Array.isArray(query.company)
    ? ""
    : query.company;
  const rawDate = Array.isArray(query.date) ? "" : query.date;
  const scope = query.scope === "Standalone" ? "Standalone" : "Consolidated";
  const cutoffMode = query.cutoffMode === "public" ? "public" : "replay";
  const runIdParam = Array.isArray(query.runId) ? undefined : query.runId;

  let backendConnected = false;
  let backendError: string | null = null;
  let sourceStatus: SourceStatusResponse | null = null;
  let apiCompanies: CompanySummary[] = [];
  let apiRuns: ResearchRunSummary[] = [];

  try {
    const [compRes, statusRes, runsRes] = await Promise.all([
      serverApiFetch<{ companies: CompanySummary[] }>("/api/companies"),
      serverApiFetch<SourceStatusResponse>("/api/sources/status"),
      serverApiFetch<{ runs: ResearchRunSummary[] }>("/api/research/runs"),
    ]);
    backendConnected = true;
    apiCompanies = compRes.companies;
    sourceStatus = statusRes;
    apiRuns = runsRes.runs;
  } catch (err) {
    backendConnected = false;
    backendError = backendOfflineMessage(err);
  }

  if (backendConnected && apiCompanies.length > 0) {
    const isFixtureOverride =
      rawCompany !== undefined &&
      !apiCompanies.some((c) => c.company_id === rawCompany) &&
      fixtureCompanies.some((c) => c.id === rawCompany);

    if (!isFixtureOverride) {
      const companiesList = apiCompanies.map((c) => ({
        id: c.company_id,
        name: c.display_name || c.legal_name,
      }));
      const selectedCompany =
        rawCompany && companiesList.some((c) => c.id === rawCompany)
          ? rawCompany
          : companiesList[0].id;
      const latestRunForCompany = apiRuns.find(
        (r) => r.company_id === selectedCompany && r.status === "published",
      );
      const selectedDate =
        rawDate ?? latestRunForCompany?.as_of ?? todayIstDate();

      let report: ResearchReport | null = null;
      let error: string | null = null;
      let activeRun: ResearchRunSummary | null = null;
      let vaultLatestVersion = 1;

      if (rawCompany && !companiesList.some((c) => c.id === rawCompany)) {
        error = `Company "${rawCompany}" was not found in Atlas.`;
      } else if (!isValidIsoDate(selectedDate)) {
        error = "Choose a listed company and a valid as-of date.";
      } else {
        const candidateRun = runIdParam
          ? apiRuns.find(
              (r) =>
                r.run_id === runIdParam &&
                r.company_id === selectedCompany &&
                (!r.as_of || r.as_of <= selectedDate),
            ) ?? null
          : apiRuns.find(
              (r) =>
                r.company_id === selectedCompany &&
                r.status === "published" &&
                r.reporting_scope === scope &&
                r.cutoff_mode === cutoffMode &&
                (!r.as_of || r.as_of <= selectedDate),
            ) ?? null;

        if (candidateRun) {
          const detail = await serverApiFetch<ResearchRunDetailResponse>(
            `/api/research/runs/${encodeURIComponent(candidateRun.run_id)}`,
          ).catch(() => null);
          if (detail?.report) {
            activeRun = detail.run;
            const g = detail.report.growth_calculation;
            const [prevFact, currFact, versions] = await Promise.all([
              g.previous_fact_id
                ? serverApiFetch<FactDetailResponse>(
                    `/api/evidence/${encodeURIComponent(g.previous_fact_id)}`,
                  ).catch(() => null)
                : Promise.resolve(null),
              g.current_fact_id
                ? serverApiFetch<FactDetailResponse>(
                    `/api/evidence/${encodeURIComponent(g.current_fact_id)}`,
                  ).catch(() => null)
                : Promise.resolve(null),
              serverApiFetch<{ version: number }[]>(
                `/api/vault/reports/${encodeURIComponent(detail.report.report_id)}/versions`,
              ).catch(() => []),
            ]);
            vaultLatestVersion = versions.at(-1)?.version ?? 1;
            const companyMeta = apiCompanies.find(
              (c) => c.company_id === selectedCompany,
            );
            report = mapApiReportToDeskReport(
              detail.report,
              companyMeta?.display_name || companyMeta?.legal_name || selectedCompany,
              prevFact,
              currFact,
            );
          }
        }
      }

      return (
        <ResearchDesk
          key={`${selectedCompany}/${selectedDate}/${scope}/${cutoffMode}/${runIdParam ?? ""}`}
          companies={companiesList}
          company={selectedCompany}
          date={selectedDate}
          scope={scope}
          cutoffMode={cutoffMode}
          report={report}
          error={error}
          backendConnected={true}
          backendError={null}
          sourceStatus={sourceStatus}
          activeRun={activeRun}
          vaultLatestVersion={vaultLatestVersion}
        />
      );
    }
  }

  if (backendConnected && apiCompanies.length === 0) {
    return (
      <ResearchDesk
        key="live-empty"
        companies={[]}
        company=""
        date={rawDate ?? todayIstDate()}
        scope={scope}
        cutoffMode={cutoffMode}
        report={null}
        error="Connected to Research API, but Atlas currently has 0 imported companies. Import an authorized filing first."
        backendConnected={true}
        backendError={null}
        sourceStatus={sourceStatus}
        activeRun={null}
        vaultLatestVersion={1}
      />
    );
  }

  const company = rawCompany ?? defaultSelection.company;
  const date = rawDate ?? defaultSelection.date;
  const selection = getDeskSelection(company, date);
  return (
    <ResearchDesk
      key={company + "/" + date}
      companies={fixtureCompanies}
      company={company}
      date={date}
      scope={scope}
      cutoffMode={cutoffMode}
      report={selection.report}
      error={selection.error}
      backendConnected={backendConnected}
      backendError={backendError}
      sourceStatus={sourceStatus}
      activeRun={null}
      vaultLatestVersion={1}
    />
  );
}
