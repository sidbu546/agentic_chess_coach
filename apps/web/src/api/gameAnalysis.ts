/** Phase 9A full-game analysis job client (chess-service UI endpoints). */
import { CHESS_API_URL, ChessApiError } from "./chessApi";

export interface GameAnalysisConfig {
  stage1_depth?: number;
  stage1_multipv?: number;
  stage2_depth?: number;
  stage2_multipv?: number;
  stage2_max_positions?: number;
  search_order?: "forward" | "reverse";
  deepen_cp_threshold?: number;
}

export interface AnalyzeGameRequest {
  pgn?: string;
  start_fen?: string;
  moves?: string[];
  headers?: Record<string, string>;
  result?: string;
  branch_id?: string;
  config?: GameAnalysisConfig;
}

export interface GameAnalysisJob {
  job_id: string;
  status: "queued" | "running" | "completed" | "cancelled" | "failed";
  game?: {
    game_id: string;
    revision_id: string;
    move_count: number;
    position_count: number;
  };
  config_id?: string;
  progress?: {
    stage?: string;
    positions_analyzed?: number;
    total_positions?: number;
    current_ply?: number;
    deepened?: number;
    deepen_total?: number;
    cancelled?: boolean;
  };
  error?: string | null;
  result?: {
    status: string;
    ply_count: number;
    critical_moments?: unknown[];
    diagnostics?: Record<string, unknown>;
    plies?: unknown[];
    review_report?: Record<string, unknown>;
  };
}

async function call<T>(method: "GET" | "POST", path: string, body?: unknown): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${CHESS_API_URL}${path}`, {
      method,
      headers: body === undefined ? undefined : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ChessApiError("network", `Chess API unreachable at ${CHESS_API_URL}`, 0);
  }
  const json = (await res.json().catch(() => null)) as { error?: { code?: string; message?: string; details?: Record<string, unknown> } } | T;
  if (!res.ok) {
    const e = (json as { error?: { code?: string; message?: string; details?: Record<string, unknown> } })?.error;
    throw new ChessApiError((e?.code as never) ?? "http", e?.message ?? `HTTP ${res.status}`, res.status, e?.details);
  }
  return json as T;
}

export const gameAnalysisApi = {
  submit: (req: AnalyzeGameRequest) => call<GameAnalysisJob>("POST", "/v1/analyze-game", req),
  get: (jobId: string) => call<GameAnalysisJob>("GET", `/v1/analyze-game/${jobId}`),
  cancel: (jobId: string) => call<GameAnalysisJob>("POST", `/v1/analyze-game/${jobId}/cancel`),
};
