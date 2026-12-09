import { create } from "zustand";
import { createJSONStorage, persist, type StateStorage } from "zustand/middleware";

/** Fixed panel heights — only the left/right width split is user-adjustable. */
export const FIXED_LAYOUT = {
  notationPx: 175,
} as const;

/** Engine panel height: header + top/bottom pad + N fixed-height lines. */
export function enginePanelHeightPx(multipv: number): number {
  const lines = Math.max(1, Math.min(5, Math.round(multipv)));
  const header = 44;
  const padY = 8;
  const line = 28;
  const gap = 2;
  return header + padY * 2 + lines * line + Math.max(0, lines - 1) * gap;
}

interface LayoutState {
  /** Right column width as percent of workspace (left gets the rest). */
  rightPct: number;
  set: (patch: Partial<Omit<LayoutState, "set">>) => void;
}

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

export const LAYOUT_LIMITS = {
  rightPct: { min: 24, max: 55 },
} as const;

function clamp(n: number, min: number, max: number) {
  return Math.min(max, Math.max(min, n));
}

export const useLayout = create<LayoutState>()(
  persist(
    (set) => ({
      rightPct: 34,
      set: (patch) =>
        set((s) => ({
          ...s,
          ...patch,
          rightPct: clamp(patch.rightPct ?? s.rightPct, LAYOUT_LIMITS.rightPct.min, LAYOUT_LIMITS.rightPct.max),
        })),
    }),
    {
      name: "think64-layout",
      version: 3,
      storage: createJSONStorage(() => safeStorage),
      partialize: (s) => ({ rightPct: s.rightPct }),
      migrate: (persisted) => {
        const p = (persisted ?? {}) as { rightPct?: number };
        return { rightPct: typeof p.rightPct === "number" ? p.rightPct : 34 };
      },
    },
  ),
);
