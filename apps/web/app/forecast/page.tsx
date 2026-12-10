import { backendOfflineMessage, serverApiFetch } from "@/lib/sentra-api-server";
import {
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
  let initialQueryError: string | null = null;

  try {
    const compRes = await serverApiFetch<{ companies: CompanySummary[] }>(
      "/api/companies",
    );
    backendConnected = true;
    companies = compRes.companies;
    if (!company && companies[0]) {
      selectedCompany = companies[0].company_id;
    }
    const priceParams = new URLSearchParams({ company_id: selectedCompany });
    if (selectedAsOf) priceParams.set("as_of", selectedAsOf);
    const [pRes, qRes, fRes] = await Promise.all([
      serverApiFetch<PriceObservationRecord[]>(
        `/api/prices?${priceParams.toString()}`,
      ).catch((err) => {
        initialQueryError =
          initialQueryError ||
          (err instanceof Error ? err.message : "Failed to load price series.");
        return [] as PriceObservationRecord[];
      }),
      serverApiFetch<QuantReceiptSuiteResponse>("/api/quant/receipts", {
        method: "POST",
        body: JSON.stringify({
          company_id: selectedCompany,
          as_of: selectedAsOf || null,
          cutoff_mode: "replay",
          reporting_scope: "Consolidated",
        }),
      }).catch((err) => {
        initialQueryError =
          initialQueryError ||
          (err instanceof Error ? err.message : "Quant receipt query failed.");
        return null;
      }),
      serverApiFetch<ForecastEvaluateResponse>("/api/forecast/evaluate", {
        method: "POST",
        body: JSON.stringify({
          company_id: selectedCompany,
          as_of: selectedAsOf || null,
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
      }).catch((err) => {
        initialQueryError =
          initialQueryError ||
          (err instanceof Error
            ? err.message
            : "Forecast evaluation query failed.");
        return null;
      }),
    ]);
    prices = pRes;
    quant = qRes;
    forecast = fRes;
  } catch (err) {
    backendConnected = false;
    backendError = backendOfflineMessage(err);
  }

  return (
    <ForecastClient
      key={`${selectedCompany}/${selectedAsOf}`}
      backendConnected={backendConnected}
      backendError={backendError || initialQueryError}
      companies={companies}
      initialCompany={selectedCompany}
      initialAsOf={selectedAsOf}
      initialPrices={prices}
      initialQuant={quant}
      initialForecast={forecast}
    />
  );
}
