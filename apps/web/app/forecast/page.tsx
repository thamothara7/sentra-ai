import {
  serverApiFetch,
  type CompanySummary,
  type ForecastEvaluateResponse,
  type PriceObservationRecord,
  type QuantReceiptSuiteResponse,
} from "@/lib/sentra-api";
import { ForecastClient } from "./forecast-client";

export const dynamic = "force-dynamic";

export default async function ForecastPage({
  searchParams,
}: {
  searchParams: Promise<{ company?: string; asOf?: string }>;
}) {
  const { company, asOf } = await searchParams;
  let backendConnected = false;
  let backendError: string | null = null;
  let companies: CompanySummary[] = [];
  let prices: PriceObservationRecord[] = [];
  let quant: QuantReceiptSuiteResponse | null = null;
  let forecast: ForecastEvaluateResponse | null = null;
  let selectedCompany = company ?? "company-a-synthetic";
  const selectedAsOf = asOf ?? "2026-05-21";

  try {
    const compRes = await serverApiFetch<{ companies: CompanySummary[] }>(
      "/api/companies",
    );
    backendConnected = true;
    companies = compRes.companies;
    if (!company && companies[0]) {
      selectedCompany = companies[0].company_id;
    }
    const [pRes, qRes, fRes] = await Promise.all([
      serverApiFetch<PriceObservationRecord[]>(
        `/api/prices?company_id=${encodeURIComponent(selectedCompany)}&as_of=${encodeURIComponent(selectedAsOf)}`,
      ).catch(() => []),
      serverApiFetch<QuantReceiptSuiteResponse>("/api/quant/receipts", {
        method: "POST",
        body: JSON.stringify({
          company_id: selectedCompany,
          as_of: selectedAsOf,
          cutoff_mode: "replay",
          reporting_scope: "Consolidated",
        }),
      }).catch(() => null),
      serverApiFetch<ForecastEvaluateResponse>("/api/forecast/evaluate", {
        method: "POST",
        body: JSON.stringify({
          company_id: selectedCompany,
          as_of: selectedAsOf,
          cutoff_mode: "replay",
          n_folds: 3,
          spec: {
            event_id: "positive_forward_return",
            horizon_steps: 5,
            lookback_steps: 5,
            threshold_return: "0",
            abstention_margin: 0.05,
          },
        }),
      }).catch(() => null),
    ]);
    prices = pRes;
    quant = qRes;
    forecast = fRes;
  } catch (err) {
    backendConnected = false;
    backendError =
      err instanceof Error ? err.message : "Backend API unavailable";
  }

  return (
    <ForecastClient
      backendConnected={backendConnected}
      backendError={backendError}
      companies={companies}
      initialCompany={selectedCompany}
      initialAsOf={selectedAsOf}
      initialPrices={prices}
      initialQuant={quant}
      initialForecast={forecast}
    />
  );
}
