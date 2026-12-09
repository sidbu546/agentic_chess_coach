import { create } from "zustand";
import type { BoardAnnotations, CheckedClaim, CoachLine, CoachResponse } from "./types";

export interface ChatMessage {
  id: string;
  role: "user" | "coach";
  text: string;
  /** positionKey() of the board position this message is about. */
  positionKey: string;
  /** Node in the game tree the message was asked at, so clicking it can jump back there. */
  nodeId: string;
  /** FEN of that position, sent with the chat history. */
  fen?: string;
  status: "pending" | "ok" | "error";
  annotations?: BoardAnnotations;
  claims?: CheckedClaim[];
  lines?: CoachLine[];
  toolsUsed?: string[];
  model?: string;
  tier?: CoachResponse["tier"];
  usage?: CoachResponse["usage"];
  /** Result of applying coach workspace_actions on the board (Phase 9). */
  workspaceFeedback?: { ok: boolean; message: string }[];
}

interface CoachState {
  messages: ChatMessage[];
  /** Coach message whose arrows/highlights are drawn on the board (only on its own position). */
  shownId: string | null;
  /** Session-scoped verified variations (Phase 9.0); not long-term player memory. */
  knownVariations: CoachLine[];
  lastShownVariationId: string | null;
  add: (m: ChatMessage) => void;
  update: (id: string, patch: Partial<ChatMessage>) => void;
  show: (id: string | null) => void;
  registerVariations: (lines: CoachLine[] | undefined) => void;
  rememberShownVariation: (id: string | null) => void;
  clear: () => void;
}

function withIds(lines: CoachLine[]): CoachLine[] {
  return lines
    .filter((l) => l.steps?.length)
    .map((l) => ({
      ...l,
      variation_id: l.variation_id,
      label: l.label || l.title || l.steps.map((s) => s.san).join(" "),
    }));
}

export const useCoach = create<CoachState>()((set) => ({
  messages: [],
  shownId: null,
  knownVariations: [],
  lastShownVariationId: null,
  add: (m) => set((s) => ({ messages: [...s.messages, m] })),
  update: (id, patch) => set((s) => ({ messages: s.messages.map((m) => (m.id === id ? { ...m, ...patch } : m)) })),
  show: (id) => set({ shownId: id }),
  registerVariations: (lines) =>
    set((s) => {
      if (!lines?.length) return s;
      const incoming = withIds(lines);
      const byKey = new Map<string, CoachLine>();
      for (const v of s.knownVariations) {
        const k = v.variation_id || `${v.start_fen}|${v.steps.map((x) => x.uci).join(" ")}`;
        byKey.set(k, v);
      }
      for (const v of incoming) {
        const k = v.variation_id || `${v.start_fen}|${v.steps.map((x) => x.uci).join(" ")}`;
        byKey.set(k, { ...byKey.get(k), ...v });
      }
      return { knownVariations: [...byKey.values()].slice(-12) };
    }),
  rememberShownVariation: (id) => set({ lastShownVariationId: id }),
  clear: () => set({ messages: [], shownId: null, knownVariations: [], lastShownVariationId: null }),
}));

/** Stable per-browser player id; player memory is keyed by it (no accounts yet). */
export function playerId(): string {
  const k = "think64-player-id";
  try {
    let id = localStorage.getItem(k);
    if (!id) {
      id = `p_${crypto.randomUUID()}`;
      localStorage.setItem(k, id);
    }
    return id;
  } catch {
    return "p_anonymous";
  }
}

/** One id per page load, so player memory can group questions into sessions. */
export function sessionId(): string {
  const k = "think64-session-id";
  try {
    let id = sessionStorage.getItem(k);
    if (!id) {
      id = `s_${crypto.randomUUID()}`;
      sessionStorage.setItem(k, id);
    }
    return id;
  } catch {
    return "s_default";
  }
}
