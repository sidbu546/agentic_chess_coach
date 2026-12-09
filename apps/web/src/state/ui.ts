import { create } from "zustand";
import type { DrawShape } from "@lichess-org/chessground/draw";

export type WorkspaceMode = "analysis" | "review" | "explanations";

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
  /** Analysis = coach; Review = deterministic labels; Explanations = AI game narrative. */
  workspaceMode: WorkspaceMode;
  set: (patch: Partial<Omit<UiState, "set">>) => void;
}

export const useUi = create<UiState>()((set) => ({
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
}));
