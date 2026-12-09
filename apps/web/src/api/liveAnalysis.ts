/** Streaming interactive Stockfish client (POST /v1/analyze-live SSE). */
import type { CandidateLine, PositionRef, Score } from "@schema";
import { CHESS_API_URL, positionKey } from "./chessApi";

export interface LiveEngineInfo {
  name: string;
  version: string;
}

export interface LiveUpdate {
  type: "update";
  generation: number;
  engine: LiveEngineInfo;
  depth: number;
  seldepth: number;
  nodes: number;
  nps: number;
  time_ms: number;
  multipv: number;
  candidates: CandidateLine[];
  terminal?: boolean;
  position_fen?: string;
}

export type LiveEvent =
  | { type: "started"; generation?: number; engine?: LiveEngineInfo | null; multipv?: number; max_depth?: number }
  | LiveUpdate
  | { type: "stopped"; reason?: string; generation?: number }
  | { type: "error"; code?: string; message?: string };

export interface AnalyzeLiveRequest {
  position: PositionRef;
  multipv?: number;
  max_depth?: number;
  reset_game?: boolean;
}

/** Parse SSE frames from a byte stream. */
async function* readSse(stream: ReadableStream<Uint8Array>, signal?: AbortSignal): AsyncGenerator<{ event: string; data: string }> {
  const reader = stream.getReader();
  const decoder = new TextDecoder();
  let buffer = "";
  try {
    while (true) {
      if (signal?.aborted) break;
      const { done, value } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });
      let sep: number;
      while ((sep = buffer.indexOf("\n\n")) >= 0) {
        const frame = buffer.slice(0, sep);
        buffer = buffer.slice(sep + 2);
        let event = "message";
        const dataLines: string[] = [];
        for (const line of frame.split("\n")) {
          if (line.startsWith("event:")) event = line.slice(6).trim();
          else if (line.startsWith("data:")) dataLines.push(line.slice(5).trim());
        }
        if (dataLines.length) yield { event, data: dataLines.join("\n") };
      }
    }
  } finally {
    try {
      reader.releaseLock();
    } catch {
      /* ignore */
    }
  }
}

/**
 * Open a continuous analysis session. Yields parsed events until the stream ends
 * or `signal` aborts. Callers must abort when the position changes.
 */
export async function* streamAnalyzeLive(
  req: AnalyzeLiveRequest,
  signal?: AbortSignal,
): AsyncGenerator<LiveEvent> {
  const res = await fetch(`${CHESS_API_URL}/v1/analyze-live`, {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "text/event-stream" },
    body: JSON.stringify(req),
    signal,
  });
  if (!res.ok) {
    let message = `HTTP ${res.status}`;
    let code = "http";
    try {
      const body = await res.json();
      message = body?.error?.message ?? message;
      code = body?.error?.code ?? code;
    } catch {
      /* ignore */
    }
    yield { type: "error", code, message };
    return;
  }
  if (!res.body) {
    yield { type: "error", code: "http", message: "No response body from analyze-live" };
    return;
  }
  for await (const frame of readSse(res.body, signal)) {
    if (signal?.aborted) break;
    try {
      const payload = JSON.parse(frame.data) as LiveEvent;
      yield payload;
    } catch {
      /* skip malformed frame */
    }
  }
}

export function livePositionKey(ref: PositionRef): string {
  return positionKey(ref);
}

export function topScore(candidates: CandidateLine[]): Score | null {
  return candidates[0]?.score ?? null;
}
