import { create } from "zustand";
import { persist } from "zustand/middleware";
import type { DrawShape } from "@lichess-org/chessground/draw";
import { jsonStorage } from "./persistStorage";

/** Primary workspace modes. Game Explanations is integrated into Game Review (Phase 9D). */
export type WorkspaceMode = "analysis" | "review";

interface UiState {
  editing: boolean;
  /** Shapes previewed while hovering a fact, an engine line or a coach claim. */
  hoverShapes: DrawShape[];
  engineOn: boolean;
  multipv: number;
  depth: number;
  /** True while a move waits for the chess API to confirm it. */
  moveInFlight: boolean;
  importOpen: boolean;
  settingsOpen: boolean;
  /** Analysis = free exploration + coach; Review = import → report → interactive coach. */
  workspaceMode: WorkspaceMode;
  set: (patch: Partial<Omit<UiState, "set">>) => void;
}

export const useUi = create<UiState>()(
  persist(
    (set) => ({
      editing: false,
      hoverShapes: [],
      engineOn: true,
      multipv: 3,
      /** Max search depth for continuous interactive analysis (99 ≈ infinite). */
      depth: 40,
      moveInFlight: false,
      importOpen: false,
      settingsOpen: false,
      workspaceMode: "analysis",
      set: (patch) => set(patch),
    }),
    {
      name: "think64-ui",
      storage: jsonStorage(),
      version: 1,
      partialize: (s) => ({
        engineOn: s.engineOn,
        multipv: s.multipv,
        depth: s.depth,
        workspaceMode: s.workspaceMode,
      }),
    },
  ),
);
