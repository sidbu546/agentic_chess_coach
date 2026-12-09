import { COACH_API_URL, CoachApiError } from "@/coach/coachApi";

export type GameUrlImportResult = {
  provider: "lichess" | "chesscom" | string;
  game_id: string;
  pgn: string;
  source_url: string;
};

export async function importGameUrl(url: string): Promise<GameUrlImportResult> {
  let res: Response;
  try {
    res = await fetch(`${COACH_API_URL}/v1/import-game-url`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ url }),
    });
  } catch {
    throw new CoachApiError(`The coach service isn't reachable at ${COACH_API_URL}.`, true);
  }
  const body = (await res.json().catch(() => null)) as
    | (GameUrlImportResult & { error?: { message?: string; code?: string } })
    | { error?: { message?: string; code?: string } }
    | null;
  if (!res.ok) {
    throw new CoachApiError(body?.error?.message ?? `Import failed (HTTP ${res.status})`, false);
  }
  return body as GameUrlImportResult;
}
