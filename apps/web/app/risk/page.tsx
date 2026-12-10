import { backendOfflineMessage, serverApiFetch } from "@/lib/sentra-api-server";
import {
  type CompanySummary,
  type PaperRiskResponse,
} from "@/lib/sentra-api";
import { RiskClient } from "./risk-client";

export const dynamic = "force-dynamic";

export default async function RiskPage() {
  let backendConnected = false;
  let backendError: string | null = null;
  let companies: CompanySummary[] = [];
  let initialResult: PaperRiskResponse | null = null;

  let simError: string | null = null;
  try {
    const compRes = await serverApiFetch<{ companies: CompanySummary[] }>(
      "/api/companies",
    );
    backendConnected = true;
    companies = compRes.companies;
    const first = companies[0]?.company_id ?? "company-a-synthetic";
    initialResult = await serverApiFetch<PaperRiskResponse>(
      "/api/risk/simulate",
      {
        method: "POST",
        body: JSON.stringify({
          paper_simulation_only: true,
          as_of: "2026-05-21",
          cutoff_mode: "replay",
          total_capital_inr: "1000",
          holdings: [
            {
              company_id: first,
              label: companies[0]?.display_name || first,
              sector: "IT",
              notional_inr: "350",
            },
          ],
          limits: {
            max_single_position_pct: "25",
            max_sector_exposure_pct: "40",
            max_gross_exposure_pct: "100",
            min_cash_buffer_pct: "10",
            max_holding_volatility_pct: "40",
          },
          scenario: {
            scenario_id: "paper-risk-default",
            name: "Hypothetical rate and margin shock",
            market_shock_pct: "-10",
            definition_note:
              "Paper simulation only: assume -10% valuation stress.",
          },
        }),
      },
    ).catch((err) => {
      simError =
        err instanceof Error ? err.message : "Initial simulation failed.";
      return null;
    });
  } catch (err) {
    backendConnected = false;
    backendError = backendOfflineMessage(err);
  }

  return (
    <RiskClient
      key={companies[0]?.company_id ?? "empty"}
      backendConnected={backendConnected}
      backendError={backendError || simError}
      companies={companies}
      initialCompany={companies[0]?.company_id ?? "company-a-synthetic"}
      initialAsOf="2026-05-21"
      initialResult={initialResult}
    />
  );
}
