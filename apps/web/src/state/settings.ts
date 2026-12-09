import { create } from "zustand";
import { createJSONStorage, persist, type StateStorage } from "zustand/middleware";

export const BOARD_THEMES = {
  // Classic wood (default) — muted, high contrast with pieces and arrows.
  brown: { label: "Wood", light: "#e8d0a9", dark: "#b58863" },
  // Muted olive / study-board green.
  green: { label: "Olive", light: "#e3eec8", dark: "#769656" },
  gray: { label: "Gray", light: "#e9ecef", dark: "#7a828a" },
  blue: { label: "Blue", light: "#d8e2e8", dark: "#6f8796" },
  // Legacy bright theme kept for configurability.
  orange: { label: "Orange", light: "#ffffff", dark: "#f28c28" },
} as const;
export type BoardTheme = keyof typeof BOARD_THEMES;

export const PIECE_SETS = { staunty: "Staunty", cburnett: "Cburnett" } as const;
export type PieceSet = keyof typeof PIECE_SETS;

export type Orientation = "white" | "black";

interface Settings {
  boardTheme: BoardTheme;
  pieceSet: PieceSet;
  showCoordinates: boolean;
  showDests: boolean;
  highlightLastMove: boolean;
  animation: boolean;
  scrollToNavigate: boolean;
  showEvalBar: boolean;
  showEngineArrows: boolean;
  /** When true, hovering an engine PV draws the full multi-move sequence; default is first move only. */
  showFullEnginePvArrows: boolean;
  showCoachArrows: boolean;
  autoQueen: boolean;
  orientation: Orientation;
  set: (patch: Partial<Omit<Settings, "set">>) => void;
}

// localStorage may be missing or throw (private windows, blocked storage): never let that break the app.
const safeStorage: StateStorage = {
  getItem: (k) => {
    try {
      return localStorage.getItem(k);
    } catch {
      return null;
    }
  },
  setItem: (k, v) => {
    try {
      localStorage.setItem(k, v);
    } catch {
      /* ignore */
    }
  },
  removeItem: (k) => {
    try {
      localStorage.removeItem(k);
    } catch {
      /* ignore */
    }
  },
};

export const useSettings = create<Settings>()(
  persist(
    (set) => ({
      boardTheme: "brown",
      pieceSet: "staunty",
      showCoordinates: true,
      showDests: true,
      highlightLastMove: true,
      animation: true,
      scrollToNavigate: true,
      showEvalBar: true,
      showEngineArrows: true,
      showFullEnginePvArrows: false,
      showCoachArrows: true,
      autoQueen: false,
      orientation: "white",
      set: (patch) => set(patch),
    }),
    {
      name: "think64-settings",
      storage: createJSONStorage(() => safeStorage),
      version: 2,
      migrate: (persisted, version) => {
        const p = (persisted ?? {}) as Partial<Settings>;
        if (version < 2) {
          return {
            ...p,
            boardTheme: p.boardTheme === "orange" || !p.boardTheme ? "brown" : p.boardTheme,
            showFullEnginePvArrows: p.showFullEnginePvArrows ?? false,
            showCoachArrows: p.showCoachArrows ?? true,
          };
        }
        return p as Settings;
      },
    },
  ),
);
