import { create } from "zustand";
import type { CandidateLine } from "@schema";
import type { LiveEngineInfo } from "@/api/liveAnalysis";

export type LiveStatus = "idle" | "connecting" | "searching" | "complete" | "error";

interface LiveAnalysisState {
  positionKey: string | null;
  generation: number;
  /** True after a position change until the first matching update arrives. */
  pending: boolean;
  status: LiveStatus;
  engine: LiveEngineInfo | null;
  depth: number;
  seldepth: number;
  nodes: number;
  nps: number;
  time_ms: number;
  multipv: number;
  candidates: CandidateLine[];
  error: string | null;
  /** Last score kept across position changes for smooth eval-bar transitions. */
  displayCandidates: CandidateLine[];
  set: (patch: Partial<Omit<LiveAnalysisState, "set" | "resetForPosition" | "clear">>) => void;
  resetForPosition: (key: string) => void;
  clear: () => void;
}

const empty = {
  positionKey: null as string | null,
  generation: 0,
  pending: false,
  status: "idle" as LiveStatus,
  engine: null as LiveEngineInfo | null,
  depth: 0,
  seldepth: 0,
  nodes: 0,
  nps: 0,
  time_ms: 0,
  multipv: 3,
  candidates: [] as CandidateLine[],
  error: null as string | null,
};

export const useLiveAnalysis = create<LiveAnalysisState>()((set, get) => ({
  ...empty,
  displayCandidates: [],
  set: (patch) => set(patch),
  resetForPosition: (key) => {
    const prev = get().displayCandidates;
    set({
      ...empty,
      positionKey: key,
      pending: true,
      status: "connecting",
      // Keep prior display candidates until a fresh update arrives (smooth eval bar).
      displayCandidates: prev,
    });
  },
  clear: () => set({ ...empty, displayCandidates: [], pending: false }),
}));
