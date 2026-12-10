import "server-only";

import { ApiClientError, extractApiErrorMessage } from "./sentra-api";

export function apiOrigin(): string {
  return (process.env.SENTRA_API_ORIGIN || "http://127.0.0.1:8000").replace(
    /\/$/,
    "",
  );
}

export function backendOfflineMessage(cause?: unknown): string {
  const configured = Boolean(process.env.SENTRA_API_ORIGIN?.trim());
  if (
    !configured &&
    (process.env.VERCEL === "1" || process.env.NODE_ENV === "production")
  ) {
    return "Research API is unreachable because SENTRA_API_ORIGIN is not set on this deployment (defaulting to http://127.0.0.1:8000). Deploy apps/api and set SENTRA_API_ORIGIN in environment settings.";
  }
  if (cause instanceof Error && cause.message) {
    return cause.message;
  }
  return `Research API unavailable at ${apiOrigin()}.`;
}

export async function serverApiFetch<T>(
  path: string,
  init?: RequestInit,
): Promise<T> {
  const headers = new Headers(init?.headers);
  if (init?.body && !headers.has("Content-Type")) {
    headers.set("Content-Type", "application/json");
  }
  const backendToken = process.env.SENTRA_BACKEND_ACCESS_TOKEN?.trim();
  if (backendToken) headers.set("Authorization", `Bearer ${backendToken}`);

  const response = await fetch(`${apiOrigin()}${path}`, {
    ...init,
    cache: "no-store",
    signal: AbortSignal.timeout(4000),
    headers,
  });
  if (!response.ok) {
    const err = await response.json().catch(() => ({}));
    throw new ApiClientError(
      extractApiErrorMessage(err, `Backend returned HTTP ${response.status}.`),
      response.status,
      typeof err.error_code === "string" ? err.error_code : null,
    );
  }
  return response.json();
}
