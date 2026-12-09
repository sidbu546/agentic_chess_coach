/**
 * Phase 9D — unified Game Review session lifecycle.
 * Stages: import → analyzing → report → interactive (coach + Stockfish).
 */
import { create } from "zustand";
import { ROOT_ID, useGameTree } from "@/state/gameTree";
import { useGameAnalysis } from "@/state/gameAnalysis";
import { useGameExplanations } from "@/state/gameExplanations";
import { useUi } from "@/state/ui";
import { useCoach } from "@/coach/coachStore";
import { useConversationHistory } from "@/coach/conversationHistory";

export type ReviewStage = "idle" | "import" | "analyzing" | "report" | "interactive";
export type ReviewPerspective = "observer" | "white" | "black";

export interface ReviewSessionState {
  sessionId: string | null;
  stage: ReviewStage;
  perspective: ReviewPerspective;
  /** Game version bound when analysis completed / Start Review pressed. */
  boundGameVersion: number | null;
  /** True after the user has started interactive review for this session (Resume vs Start). */
  reviewStarted: boolean;
  summaryRequested: boolean;
  summaryError: string | null;
  importOpen: boolean;
  set: (
    patch: Partial<
      Omit<
        ReviewSessionState,
        | "set"
        | "openImport"
        | "closeImport"
        | "beginAnalysis"
        | "startInteractive"
        | "resumeInteractive"
        | "viewReport"
        | "newReview"
        | "reset"
      >
    >,
  ) => void;
  openImport: () => void;
  closeImport: () => void;
  beginAnalysis: () => Promise<void>;
  startInteractive: () => Promise<void>;
  resumeInteractive: () => void;
  viewReport: () => void;
  newReview: () => void;
  reset: () => void;
}

function newSessionId() {
  return `rev_${Date.now().toString(36)}_${Math.random().toString(36).slice(2, 8)}`;
}

const empty = {
  sessionId: null as string | null,
  stage: "idle" as ReviewStage,
  perspective: "observer" as ReviewPerspective,
  boundGameVersion: null as number | null,
  reviewStarted: false,
  summaryRequested: false,
  summaryError: null as string | null,
  importOpen: false,
};

export const useReviewSession = create<ReviewSessionState>()((set, get) => ({
  ...empty,
  set: (patch) => set(patch),
  openImport: () => set({ importOpen: true, stage: get().stage === "idle" ? "import" : get().stage }),
  closeImport: () => set({ importOpen: false }),
  beginAnalysis: async () => {
    set({
      stage: "analyzing",
      importOpen: false,
      reviewStarted: false,
      summaryRequested: false,
      summaryError: null,
    });
    useUi.getState().set({ workspaceMode: "review" });
    await useGameAnalysis.getState().submitMainline();
    // Poll until terminal; gameAnalysis already polls internally — watch via short wait loop.
    const wait = async () => {
      for (let i = 0; i < 600; i++) {
        const job = useGameAnalysis.getState().job;
        if (!job) break;
        if (job.status === "completed" && job.result?.review_report) {
          set({
            stage: "report",
            sessionId: get().sessionId || newSessionId(),
            boundGameVersion: useGameTree.getState().gameVersion,
            reviewStarted: false,
            summaryRequested: false,
          });
          return;
        }
        if (job.status === "failed" || job.status === "cancelled") {
          set({ stage: "import" });
          return;
        }
        await new Promise((r) => setTimeout(r, 400));
      }
    };
    void wait();
  },
  startInteractive: async () => {
    const tree = useGameTree.getState();
    tree.goTo(ROOT_ID);
    const analysis = useGameAnalysis.getState().job;
    const perspective = get().perspective;
    useGameExplanations.getState().setPerspective(perspective === "observer" ? "observer" : perspective);
    // Interactive workspace is available immediately — summary runs in the background.
    // Engine lines should load for the starting position as soon as the panel appears.
    set({
      stage: "interactive",
      sessionId: get().sessionId || newSessionId(),
      boundGameVersion: tree.gameVersion,
      reviewStarted: true,
      summaryError: null,
    });
    useUi.getState().set({ workspaceMode: "review", engineOn: true });
    useConversationHistory.getState().startFresh();
    useCoach.getState().clear();

    useCoach.getState().add({
      id: `rev_summary_pending_${Date.now()}`,
      role: "coach",
      text: "Preparing an AI overview of this game from the deterministic review evidence…\n\nYou can navigate moves and use Stockfish while this loads.",
      positionKey: "review-summary",
      nodeId: ROOT_ID,
      fen: tree.nodes[ROOT_ID]?.fen || "",
      status: "pending",
    });

    if (!analysis?.result?.review_report) return;
    if (get().summaryRequested) return;
    set({ summaryRequested: true });

    void (async () => {
      const pendingId = useCoach.getState().messages.find((m) => m.status === "pending")?.id;
      try {
        await useGameExplanations.getState().start({ force: false, mode: "summary", maxMoments: 4 });
        const art = useGameExplanations.getState().job?.artifact as
          | { user_facing?: { summary?: string }; narrative?: { summary?: string }; status?: string; error?: string }
          | undefined;
        const summary = art?.user_facing?.summary || art?.narrative?.summary || null;
        const status = useGameExplanations.getState().job?.status || art?.status;
        if (summary && pendingId) {
          useCoach.getState().update(pendingId, { text: summary, status: "ok" });
        } else if (summary) {
          useCoach.getState().add({
            id: `rev_summary_${Date.now()}`,
            role: "coach",
            text: summary,
            positionKey: "review-summary",
            nodeId: ROOT_ID,
            fen: useGameTree.getState().nodes[ROOT_ID]?.fen || "",
            status: "ok",
          });
        } else {
          const err =
            useGameExplanations.getState().error ||
            art?.error ||
            (status === "failed" ? "AI game summary failed." : "AI game summary is unavailable right now.");
          set({ summaryError: err });
          const text = `I couldn't generate the AI game summary yet.\n\n**${err}**\n\nDeterministic Game Review stats remain available via **View Report**. Live Stockfish and board navigation still work — ask “Summarize my game” to retry.`;
          if (pendingId) useCoach.getState().update(pendingId, { text, status: "ok" });
        }
      } catch (e) {
        const msg = (e as Error).message || "AI summary failed";
        set({ summaryError: msg, summaryRequested: false });
        const text = `I couldn't generate the AI game summary yet.\n\n**${msg}**\n\nYou can still navigate the game, use Stockfish, and open **View Report**.`;
        if (pendingId) useCoach.getState().update(pendingId, { text, status: "ok" });
      }
    })();
  },
  resumeInteractive: () => {
    set({ stage: "interactive" });
    useUi.getState().set({ workspaceMode: "review", engineOn: true });
  },
  viewReport: () => {
    set({ stage: "report" });
    useUi.getState().set({ workspaceMode: "review" });
  },
  newReview: () => {
    useGameExplanations.getState().clear();
    useGameAnalysis.getState().clear();
    set({
      ...empty,
      importOpen: true,
      stage: "import",
      sessionId: newSessionId(),
    });
    useUi.getState().set({ workspaceMode: "review" });
  },
  reset: () => set({ ...empty }),
}));

/** Enter Game Review from the rail: resume if compatible, else open import. */
export function enterGameReviewFromRail() {
  const rs = useReviewSession.getState();
  const tree = useGameTree.getState();
  const analysis = useGameAnalysis.getState().job;
  const hasReport =
    analysis?.status === "completed" &&
    analysis.result?.review_report &&
    rs.boundGameVersion === tree.gameVersion;

  useUi.getState().set({ workspaceMode: "review" });

  if (hasReport && (rs.stage === "interactive" || rs.stage === "report")) {
    // Keep current stage (resume).
    return;
  }
  if (hasReport) {
    useReviewSession.setState({ stage: "report", sessionId: rs.sessionId || newSessionId() });
    return;
  }
  // Has moves but no review — open import (can choose current game).
  rs.openImport();
}
