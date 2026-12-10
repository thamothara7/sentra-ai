import type { DataMode } from "@/lib/research";
import { backendOfflineMessage, serverApiFetch } from "@/lib/sentra-api-server";
import type { SourceStatusResponse } from "@/lib/sentra-api";
import { SettingsClient } from "./settings-client";

export const dynamic = "force-dynamic";

export default async function SettingsPage() {
  const originConfigured = Boolean(process.env.SENTRA_API_ORIGIN?.trim());
  let backendConnected = false;
  let backendError: string | null = null;
  let modeLabel: DataMode = "DEMO DATA";

  try {
    await serverApiFetch<{ status: string }>("/api/health");
    backendConnected = true;
    const sources = await serverApiFetch<SourceStatusResponse>(
      "/api/sources/status",
    ).catch(() => null);
    if (sources?.genuine_documents_count) {
      modeLabel = sources.synthetic_documents_count ? "MIXED" : "GENUINE FILING";
    }
  } catch (err) {
    backendConnected = false;
    backendError = backendOfflineMessage(err);
  }

  return (
    <SettingsClient
      backendConnected={backendConnected}
      originConfigured={originConfigured}
      backendError={backendError}
      modeLabel={modeLabel}
    />
  );
}
