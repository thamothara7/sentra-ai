"use server";
import { revalidatePath } from "next/cache";
import { api, type EventRecord } from "./api";

export async function submitShock(
  reportId: string,
  payload: unknown,
): Promise<{ message: string; ok: boolean }> {
  if (!/^rpt-[a-z0-9-]+$/i.test(reportId))
    return { message: "Invalid report ID.", ok: false };
  try {
    const event = await api<EventRecord>(
      `/api/vault/reports/${encodeURIComponent(reportId)}/events`,
      payload,
    );
    revalidatePath("/shocklab");
    return { message: `${event.outcome} · ${event.reason}`, ok: true };
  } catch (error) {
    return {
      message:
        error instanceof Error ? error.message : "ShockLab request failed.",
      ok: false,
    };
  }
}
