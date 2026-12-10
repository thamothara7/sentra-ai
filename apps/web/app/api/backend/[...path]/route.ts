import type { NextRequest } from "next/server";

export const dynamic = "force-dynamic";

const SEGMENT_RE = /^[a-zA-Z0-9._:-]+$/;

async function forward(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> },
) {
  const { path } = await context.params;
  if (!path.length || !path.every((segment) => SEGMENT_RE.test(segment))) {
    return Response.json(
      { error_code: "invalid_proxy_path", message: "Invalid API path segment." },
      { status: 400 },
    );
  }

  const origin = (
    process.env.SENTRA_API_ORIGIN || "http://127.0.0.1:8000"
  ).replace(/\/$/, "");
  const upstreamUrl = `${origin}/api/${path.join("/")}${request.nextUrl.search}`;

  const headers = new Headers();
  const accept = request.headers.get("accept");
  if (accept) headers.set("accept", accept);
  const contentType = request.headers.get("content-type");
  if (contentType) headers.set("content-type", contentType);
  const lastEventId = request.headers.get("last-event-id");
  if (lastEventId) headers.set("last-event-id", lastEventId);
  const backendToken = process.env.SENTRA_BACKEND_ACCESS_TOKEN?.trim();
  if (backendToken) headers.set("authorization", `Bearer ${backendToken}`);

  const method = request.method;
  const body =
    method === "GET" || method === "HEAD"
      ? undefined
      : await request.arrayBuffer();

  try {
    const upstream = await fetch(upstreamUrl, {
      method,
      headers,
      body,
      cache: "no-store",
      signal: request.signal,
    });

    const upstreamType = upstream.headers.get("content-type") || "";
    if (upstreamType.includes("text/event-stream") && upstream.body) {
      return new Response(upstream.body, {
        status: upstream.status,
        headers: {
          "Content-Type": "text/event-stream; charset=utf-8",
          "Cache-Control": "no-cache, no-transform",
          "X-Accel-Buffering": "no",
        },
      });
    }

    const responseText = await upstream.text();
    return new Response(responseText, {
      status: upstream.status,
      headers: {
        "Content-Type": upstreamType || "application/json",
        "Cache-Control": "no-store",
      },
    });
  } catch (error) {
    const detail =
      error instanceof Error ? error.message : "Failed to reach backend API";
    return Response.json(
      {
        error_code: "backend_unavailable",
        message: `Backend API unavailable at ${origin}: ${detail}`,
      },
      { status: 503 },
    );
  }
}

export async function GET(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> },
) {
  return forward(request, context);
}

export async function POST(
  request: NextRequest,
  context: { params: Promise<{ path: string[] }> },
) {
  return forward(request, context);
}
