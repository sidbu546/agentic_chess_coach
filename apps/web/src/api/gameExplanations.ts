import { COACH_API_URL, CoachApiError } from "@/coach/coachApi";

export type ExplanationPerspective = "white" | "black" | "observer";

export interface GameExplanationStartRequest {
  review_report: Record<string, unknown>;
  game?: Record<string, unknown> | null;
  analysis_job_id?: string | null;
  start_fen?: string | null;
  mainline_uci?: string[] | null;
  perspective?: ExplanationPerspective;
  player_id?: string;
  session_id?: string | null;
  max_moments?: number;
  prioritize_ply?: number | null;
  force?: boolean;
  mode?: "summary" | "full";
}

export interface GameExplanationJob {
  explanation_id: string;
  status: string;
  reused?: boolean;
  updated_at?: number;
  artifact?: Record<string, unknown>;
  error?: string;
}

async function call<T>(method: string, path: string, body?: unknown): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`${COACH_API_URL}${path}`, {
      method,
      headers: body !== undefined ? { "Content-Type": "application/json" } : undefined,
      body: body !== undefined ? JSON.stringify(body) : undefined,
    });
  } catch (err) {
    if ((err as Error).name === "AbortError") throw err;
    throw new CoachApiError(`The coach service isn't reachable at ${COACH_API_URL}.`, true);
  }
  const data = (await res.json().catch(() => null)) as
    | (T & { error?: { message?: string } })
    | { error?: { message?: string } }
    | null;
  if (!res.ok) {
    throw new CoachApiError((data as { error?: { message?: string } })?.error?.message ?? `Coach error (HTTP ${res.status})`, false);
  }
  return data as T;
}

export const gameExplanationsApi = {
  start: (req: GameExplanationStartRequest) => call<GameExplanationJob>("POST", "/v1/game-explanations", req),
  get: (id: string) => call<GameExplanationJob>("GET", `/v1/game-explanations/${id}`),
  cancel: (id: string) => call<GameExplanationJob>("POST", `/v1/game-explanations/${id}/cancel`, {}),
};
