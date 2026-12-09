/** Persisted coach conversations, each bound to a board/notation snapshot. */
import { create } from "zustand";
import { createJSONStorage, persist, type StateStorage } from "zustand/middleware";
import type { ChatMessage } from "./coachStore";
import type { CoachLine } from "./types";
import type { GameHeaders, TreeNode } from "@/state/gameTree";
import { ROOT_ID, pathTo, useGameTree } from "@/state/gameTree";
import { useCoach } from "./coachStore";

const MAX_CONVERSATIONS = 40;

export interface BoardSnapshot {
  nodes: Record<string, TreeNode>;
  headers: GameHeaders;
  result: string;
  /** Node to select on restore — last mainline move. */
  currentId: string;
}

export interface ConversationRecord {
  id: string;
  createdAt: number;
  updatedAt: number;
  /** Short label for the history list (notation or first question). */
  title: string;
  /** Last user question preview. */
  preview: string;
  moveCount: number;
  board: BoardSnapshot;
  messages: ChatMessage[];
  knownVariations: CoachLine[];
  lastShownVariationId: string | null;
}

interface ConversationHistoryState {
  /** Active conversation id (null = unsaved empty). */
  activeId: string | null;
  conversations: ConversationRecord[];
  /** Ensure an active conversation exists; returns its id. */
  ensureActive: () => string;
  /** Persist the current board + coach messages into the active conversation. */
  saveActive: () => void;
  /** Archive current (if non-empty) and start a blank conversation. */
  startFresh: () => void;
  /** Restore a saved conversation: board notation + full chat, at last move. */
  loadConversation: (id: string) => boolean;
  removeConversation: (id: string) => void;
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
      /* ignore quota */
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

function newId() {
  return `c_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 8)}`;
}

function mainlineEndId(nodes: Record<string, TreeNode>): string {
  let id = ROOT_ID;
  while (nodes[id]?.children?.length) id = nodes[id].children[0];
  return id;
}

function mainlineSans(nodes: Record<string, TreeNode>): string[] {
  const end = mainlineEndId(nodes);
  return pathTo(nodes, end)
    .slice(1)
    .map((n) => n.move?.san)
    .filter((s): s is string => !!s);
}

function titleFor(nodes: Record<string, TreeNode>, headers: GameHeaders, messages: ChatMessage[]): string {
  const event = headers.Event && headers.Event !== "?" ? headers.Event : null;
  const sans = mainlineSans(nodes);
  const notation = sans.length ? sans.slice(0, 8).join(" ") + (sans.length > 8 ? "…" : "") : "Starting position";
  const firstQ = messages.find((m) => m.role === "user" && m.status === "ok")?.text;
  if (event) return `${event} · ${notation}`;
  if (firstQ) return firstQ.length > 48 ? `${firstQ.slice(0, 48)}…` : firstQ;
  return notation;
}

function snapshotBoard(): BoardSnapshot {
  const tree = useGameTree.getState();
  // Deep-clone so later edits don't mutate history.
  const nodes = JSON.parse(JSON.stringify(tree.nodes)) as Record<string, TreeNode>;
  return {
    nodes,
    headers: { ...tree.headers },
    result: tree.result,
    currentId: mainlineEndId(nodes),
  };
}

function previewOf(messages: ChatMessage[]): string {
  for (let i = messages.length - 1; i >= 0; i--) {
    const m = messages[i];
    if (m.role === "user" && m.status === "ok") return m.text.length > 72 ? `${m.text.slice(0, 72)}…` : m.text;
  }
  return "Empty conversation";
}

export const useConversationHistory = create<ConversationHistoryState>()(
  persist(
    (set, get) => ({
      activeId: null,
      conversations: [],

      ensureActive: () => {
        const cur = get().activeId;
        if (cur && get().conversations.some((c) => c.id === cur)) return cur;
        const id = newId();
        const now = Date.now();
        const board = snapshotBoard();
        const record: ConversationRecord = {
          id,
          createdAt: now,
          updatedAt: now,
          title: titleFor(board.nodes, board.headers, []),
          preview: "New conversation",
          moveCount: mainlineSans(board.nodes).length,
          board,
          messages: [],
          knownVariations: [],
          lastShownVariationId: null,
        };
        set((s) => ({
          activeId: id,
          conversations: [record, ...s.conversations].slice(0, MAX_CONVERSATIONS),
        }));
        return id;
      },

      saveActive: () => {
        const coach = useCoach.getState();
        const meaningful = coach.messages.some((m) => m.status === "ok");
        if (!meaningful && !get().activeId) return;

        const id = get().ensureActive();
        const board = snapshotBoard();
        const messages = coach.messages.filter((m) => m.status !== "pending");
        set((s) => ({
          conversations: s.conversations.map((c) =>
            c.id === id
              ? {
                  ...c,
                  updatedAt: Date.now(),
                  title: titleFor(board.nodes, board.headers, messages),
                  preview: previewOf(messages),
                  moveCount: mainlineSans(board.nodes).length,
                  board,
                  messages: JSON.parse(JSON.stringify(messages)) as ChatMessage[],
                  knownVariations: JSON.parse(JSON.stringify(coach.knownVariations)) as CoachLine[],
                  lastShownVariationId: coach.lastShownVariationId,
                }
              : c,
          ),
        }));
      },

      startFresh: () => {
        get().saveActive();
        useCoach.getState().clear();
        const id = newId();
        const now = Date.now();
        const board = snapshotBoard();
        const record: ConversationRecord = {
          id,
          createdAt: now,
          updatedAt: now,
          title: titleFor(board.nodes, board.headers, []),
          preview: "New conversation",
          moveCount: mainlineSans(board.nodes).length,
          board,
          messages: [],
          knownVariations: [],
          lastShownVariationId: null,
        };
        set((s) => ({
          activeId: id,
          conversations: [record, ...s.conversations.filter((c) => c.messages.some((m) => m.status === "ok"))].slice(
            0,
            MAX_CONVERSATIONS,
          ),
        }));
      },

      loadConversation: (id) => {
        get().saveActive();
        const rec = get().conversations.find((c) => c.id === id);
        if (!rec) return false;
        const nodes = JSON.parse(JSON.stringify(rec.board.nodes)) as Record<string, TreeNode>;
        const endId = nodes[rec.board.currentId] ? rec.board.currentId : mainlineEndId(nodes);
        useGameTree.setState((s) => ({
          nodes,
          headers: { ...rec.board.headers },
          result: rec.board.result,
          currentId: endId,
          gameVersion: s.gameVersion + 1,
        }));
        useCoach.setState({
          messages: JSON.parse(JSON.stringify(rec.messages)) as ChatMessage[],
          shownId: null,
          knownVariations: JSON.parse(JSON.stringify(rec.knownVariations)) as CoachLine[],
          lastShownVariationId: rec.lastShownVariationId,
        });
        set({ activeId: id });
        return true;
      },

      removeConversation: (id) =>
        set((s) => ({
          conversations: s.conversations.filter((c) => c.id !== id),
          activeId: s.activeId === id ? null : s.activeId,
        })),
    }),
    {
      name: "think64-conversations",
      version: 1,
      storage: createJSONStorage(() => safeStorage),
      partialize: (s) => ({ activeId: s.activeId, conversations: s.conversations }),
    },
  ),
);
