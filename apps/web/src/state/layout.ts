import { create } from "zustand";
import { createJSONStorage, persist, type StateStorage } from "zustand/middleware";

interface LayoutState {
  /** Right column width as percent of workspace (left gets the rest). */
  rightPct: number;
  /** Engine panel share of the right column height (0–100). Coach gets the remainder. */
  enginePct: number;
  /** Notation panel height in px within the left column. */
  notationPx: number;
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
  rightPct: { min: 22, max: 48 },
  enginePct: { min: 22, max: 70 },
  notationPx: { min: 120, max: 420 },
} as const;

function clamp(n: number, min: number, max: number) {
  return Math.min(max, Math.max(min, n));
}

export const useLayout = create<LayoutState>()(
  persist(
    (set) => ({
      rightPct: 34,
      enginePct: 42,
      notationPx: 200,
      set: (patch) =>
        set((s) => {
          const next = { ...s, ...patch };
          next.rightPct = clamp(next.rightPct, LAYOUT_LIMITS.rightPct.min, LAYOUT_LIMITS.rightPct.max);
          next.enginePct = clamp(next.enginePct, LAYOUT_LIMITS.enginePct.min, LAYOUT_LIMITS.enginePct.max);
          next.notationPx = clamp(next.notationPx, LAYOUT_LIMITS.notationPx.min, LAYOUT_LIMITS.notationPx.max);
          return next;
        }),
    }),
    {
      name: "think64-layout",
      storage: createJSONStorage(() => safeStorage),
      partialize: (s) => ({ rightPct: s.rightPct, enginePct: s.enginePct, notationPx: s.notationPx }),
    },
  ),
);
