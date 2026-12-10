import type { RunEventRecord } from "./sentra-api";

export interface RunCompletePayload {
  run_id: string;
  status: string;
  report_id: string | null;
  error_code: string | null;
  error_message: string | null;
  last_sequence: number;
}

export interface StreamRunOptions {
  runId: string;
  initialLastSequence?: number;
  maxReconnects?: number;
  reconnectDelayMs?: number;
  signal?: AbortSignal;
  onEvent: (event: RunEventRecord) => void;
  onReconnect?: (lastSequence: number, attempt: number, reason: string) => void;
  onComplete: (complete: RunCompletePayload) => void;
}

class FatalSseError extends Error {}

export async function consumeRunEventsStream({
  runId,
  initialLastSequence = 0,
  maxReconnects = 4,
  reconnectDelayMs = 150,
  signal,
  onEvent,
  onReconnect,
  onComplete,
}: StreamRunOptions): Promise<RunCompletePayload> {
  let lastSequence = initialLastSequence;
  let attempts = 0;

  while (true) {
    if (signal?.aborted) {
      throw new DOMException("Aborted", "AbortError");
    }
    try {
      const response = await fetch(
        `/api/backend/research/runs/${encodeURIComponent(runId)}/events`,
        {
          method: "GET",
          cache: "no-store",
          signal,
          headers: {
            Accept: "text/event-stream",
            ...(lastSequence > 0
              ? { "Last-Event-ID": String(lastSequence) }
              : {}),
          },
        },
      );
      if (!response.ok || !response.body) {
        const msg = `SSE stream failed with HTTP ${response.status}`;
        if ([400, 401, 403, 404, 422].includes(response.status)) {
          throw new FatalSseError(msg);
        }
        throw new Error(msg);
      }

      const reader = response.body.getReader();
      const decoder = new TextDecoder();
      let buffer = "";
      let completed: RunCompletePayload | null = null;
      let streamTimedOut = false;

      const processBlock = (rawBlock: string) => {
        const block = rawBlock.trim();
        if (!block) return;
        let eventName = "message";
        let eventId = "";
        const dataLines: string[] = [];
        for (const line of block.split(/\r?\n/)) {
          if (line.startsWith("event:")) {
            eventName = line.slice(6).trim();
          } else if (line.startsWith("id:")) {
            eventId = line.slice(3).trim();
          } else if (line.startsWith("data:")) {
            dataLines.push(line.slice(5).trim());
          }
        }
        if (!dataLines.length) return;
        const payload = JSON.parse(dataLines.join("\n"));
        if (eventName === "run_event") {
          const ev = payload as RunEventRecord;
          const seq = Number(eventId || ev.sequence || 0);
          if (seq > lastSequence) {
            lastSequence = seq;
            onEvent(ev);
          }
        } else if (eventName === "run_complete") {
          completed = payload as RunCompletePayload;
        } else if (eventName === "stream_timeout") {
          streamTimedOut = true;
          const seq = Number(payload?.last_sequence ?? lastSequence);
          if (seq > lastSequence) lastSequence = seq;
        }
      };

      while (true) {
        const { done, value } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });
        const parts = buffer.split(/\r?\n\r?\n/);
        buffer = parts.pop() ?? "";
        for (const part of parts) {
          processBlock(part);
        }
      }
      if (buffer.trim()) {
        processBlock(buffer);
      }
      if (completed) {
        onComplete(completed);
        return completed;
      }
      if (streamTimedOut) {
        onReconnect?.(
          lastSequence,
          attempts,
          "Stream window rotated; resuming cleanly",
        );
        await new Promise((resolve) => setTimeout(resolve, reconnectDelayMs));
        continue;
      }
      throw new Error("SSE stream closed before terminal run_complete event");
    } catch (error) {
      if (
        (error instanceof DOMException && error.name === "AbortError") ||
        error instanceof FatalSseError
      ) {
        throw error;
      }
      attempts += 1;
      if (attempts > maxReconnects) {
        throw error instanceof Error
          ? error
          : new Error("Exceeded SSE reconnect attempts");
      }
      const message =
        error instanceof Error ? error.message : "SSE stream interrupted";
      onReconnect?.(lastSequence, attempts, message);
      await new Promise((resolve) => setTimeout(resolve, reconnectDelayMs));
    }
  }
}
