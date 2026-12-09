import { create } from "zustand";
import { gameExplanationsApi, type ExplanationPerspective, type GameExplanationJob } from "@/api/gameExplanations";
import { playerId, sessionId } from "@/coach/coachStore";
import { useGameAnalysis } from "@/state/gameAnalysis";
import { ROOT_ID, useGameTree } from "@/state/gameTree";

interface GameExplanationsState {
  job: GameExplanationJob | null;
  error: string | null;
  busy: boolean;
  perspective: ExplanationPerspective;
  selectedMomentId: string | null;
  explanationId: string | null;
  setPerspective: (p: ExplanationPerspective) => void;
  selectMoment: (momentId: string | null) => void;
  start: (opts?: {
    prioritizePly?: number | null;
    force?: boolean;
    mode?: "summary" | "full";
    maxMoments?: number;
  }) => Promise<void>;
  cancel: () => Promise<void>;
  clear: () => void;
}

function mainlineUci(): string[] {
  const { nodes } = useGameTree.getState();
  const ucis: string[] = [];
  let id = ROOT_ID;
  while (nodes[id]?.children?.[0]) {
    const child = nodes[id].children[0];
    const n = nodes[child];
    const uci = n?.move?.uci;
    if (!uci) break;
    ucis.push(uci);
    id = child;
  }
  return ucis;
}

function goToPly(ply: number) {
  // Review/explanation ply indexes the parent before the played move.
  // Navigate to the played-move node (gameTree.ply === ply + 1), matching Game Review.
  const { nodes, goTo } = useGameTree.getState();
  const targetPly = ply + 1;
  let id = ROOT_ID;
  while (true) {
    const node = nodes[id];
    if (!node) return;
    if ((node.ply ?? 0) === targetPly) {
      goTo(id);
      return;
    }
    const child = node.children?.[0];
    if (!child) return;
    id = child;
  }
}

export const useGameExplanations = create<GameExplanationsState>((set, get) => ({
  job: null,
  error: null,
  busy: false,
  perspective: "observer",
  selectedMomentId: null,
  explanationId: null,
  setPerspective: (p) => set({ perspective: p }),
  selectMoment: (momentId) => {
    set({ selectedMomentId: momentId });
    const art = get().job?.artifact as
      | { selected_moments?: Array<{ moment_id: string; ply: number }> }
      | undefined;
    const m = art?.selected_moments?.find((x) => x.moment_id === momentId);
    if (m && typeof m.ply === "number") goToPly(m.ply);
  },
  clear: () => set({ job: null, error: null, busy: false, selectedMomentId: null, explanationId: null }),
  cancel: async () => {
    const id = get().job?.explanation_id;
    if (!id) return;
    try {
      const updated = await gameExplanationsApi.cancel(id);
      set({
        job: { ...get().job!, ...updated, artifact: updated.artifact ?? get().job?.artifact },
        busy: false,
      });
    } catch (e) {
      set({ error: (e as Error).message });
    }
  },
  start: async (opts) => {
    const analysis = useGameAnalysis.getState().job;
    const report = analysis?.result?.review_report;
    if (!report) {
      set({ error: "Run Game Review first so explanations can reuse shared evidence." });
      return;
    }
    set({ busy: true, error: null });
    try {
      const startFen = useGameTree.getState().nodes[ROOT_ID]?.fen;
      const result = analysis.result as { game_id?: string; revision_id?: string } | undefined;
      const body = await gameExplanationsApi.start({
        review_report: report as Record<string, unknown>,
        game: {
          game_id: result?.game_id,
          revision_id: result?.revision_id,
          start_fen: startFen,
          mainline_uci: mainlineUci(),
          headers: useGameTree.getState().headers,
        },
        analysis_job_id: analysis?.job_id,
        start_fen: startFen,
        mainline_uci: mainlineUci(),
        perspective: get().perspective,
        player_id: playerId(),
        session_id: sessionId(),
        max_moments: opts?.maxMoments ?? (opts?.mode === "summary" ? 4 : 6),
        prioritize_ply: opts?.prioritizePly ?? null,
        force: opts?.force ?? false,
        mode: opts?.mode ?? "full",
      });
      set({
        job: body,
        busy: false,
        selectedMomentId: null,
        explanationId: body.explanation_id,
      });
    } catch (e) {
      set({ error: (e as Error).message, busy: false });
    }
  },
}));
