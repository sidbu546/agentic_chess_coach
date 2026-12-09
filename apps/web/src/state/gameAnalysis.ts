/** Associates Phase 9A job results with the current game revision (not selected node). */
import { create } from "zustand";
import type { GameAnalysisJob } from "@/api/gameAnalysis";
import { gameAnalysisApi } from "@/api/gameAnalysis";
import { ROOT_ID, useGameTree } from "@/state/gameTree";

interface GameAnalysisState {
  job: GameAnalysisJob | null;
  polling: boolean;
  error: string | null;
  submitMainline: () => Promise<void>;
  cancel: () => Promise<void>;
  clear: () => void;
}

let pollTimer: ReturnType<typeof setInterval> | null = null;

function stopPolling() {
  if (pollTimer) {
    clearInterval(pollTimer);
    pollTimer = null;
  }
}

export const useGameAnalysis = create<GameAnalysisState>((set, get) => ({
  job: null,
  polling: false,
  error: null,

  clear: () => {
    stopPolling();
    set({ job: null, polling: false, error: null });
  },

  cancel: async () => {
    const job = get().job;
    if (!job) return;
    try {
      const updated = await gameAnalysisApi.cancel(job.job_id);
      set({ job: updated, polling: updated.status === "running" || updated.status === "queued" });
      if (updated.status !== "running" && updated.status !== "queued") stopPolling();
    } catch (err) {
      set({ error: err instanceof Error ? err.message : String(err) });
    }
  },

  submitMainline: async () => {
    stopPolling();
    set({ error: null, polling: true });
    const tree = useGameTree.getState();
    const moves: string[] = [];
    let id = ROOT_ID;
    while (true) {
      const node = tree.nodes[id];
      if (!node || node.children.length === 0) break;
      const childId = node.children[0];
      const child = tree.nodes[childId];
      if (!child?.move) break;
      moves.push(child.move.uci);
      id = childId;
    }
    const startFen = tree.nodes[ROOT_ID]?.position.start_fen;
    try {
      const job = await gameAnalysisApi.submit({
        start_fen: startFen,
        moves,
        headers: tree.headers,
        result: tree.result,
        config: {
          stage1_depth: 12,
          stage1_multipv: 3,
          stage2_depth: 16,
          stage2_max_positions: 8,
          search_order: "forward",
        },
      });
      set({ job, polling: true });
      pollTimer = setInterval(async () => {
        const current = get().job;
        if (!current) return;
        try {
          const updated = await gameAnalysisApi.get(current.job_id);
          set({ job: updated });
          if (updated.status === "completed" || updated.status === "cancelled" || updated.status === "failed") {
            stopPolling();
            set({ polling: false });
          }
        } catch (err) {
          stopPolling();
          set({ polling: false, error: err instanceof Error ? err.message : String(err) });
        }
      }, 400);
    } catch (err) {
      set({ polling: false, error: err instanceof Error ? err.message : String(err) });
    }
  },
}));
