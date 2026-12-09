/**
 * Drive continuous interactive Stockfish analysis for the current board position.
 * Aborts the prior SSE session on position / multipv / max-depth / engine-off changes.
 * Rejects stale updates by position key + generation.
 */
import { useEffect, useRef } from "react";
import type { PositionRef } from "@schema";
import { streamAnalyzeLive, livePositionKey } from "@/api/liveAnalysis";
import { useLiveAnalysis } from "@/state/liveAnalysis";
import { useGameTree } from "@/state/gameTree";
import { useUi } from "@/state/ui";

const UI_THROTTLE_MS = 80;

export function useLiveAnalysisSession(position: PositionRef, enabled: boolean) {
  const multipv = useUi((s) => s.multipv);
  const maxDepth = useUi((s) => s.depth);
  const gameVersion = useGameTree((s) => s.gameVersion);
  const key = livePositionKey(position);
  const positionRef = useRef(position);
  positionRef.current = position;
  const lastGameVersion = useRef<number | null>(null);
  const throttleUntil = useRef(0);
  const pendingApply = useRef<ReturnType<typeof setTimeout> | null>(null);

  useEffect(() => {
    if (!enabled) {
      useLiveAnalysis.getState().clear();
      return;
    }

    const store = useLiveAnalysis.getState();
    store.resetForPosition(key);

    const resetGame = lastGameVersion.current !== null && lastGameVersion.current !== gameVersion;
    lastGameVersion.current = gameVersion;

    const ac = new AbortController();
    let lastGen = 0;
    let cancelled = false;

    const applyUpdate = (payload: {
      generation: number;
      engine: { name: string; version: string };
      depth: number;
      seldepth: number;
      nodes: number;
      nps: number;
      time_ms: number;
      multipv: number;
      candidates: import("@schema").CandidateLine[];
    }) => {
      if (cancelled) return;
      if (payload.generation < lastGen) return;
      lastGen = payload.generation;
      const cur = useLiveAnalysis.getState();
      if (cur.positionKey !== key) return;
      useLiveAnalysis.getState().set({
        generation: payload.generation,
        pending: false,
        status: "searching",
        engine: payload.engine,
        depth: payload.depth,
        seldepth: payload.seldepth,
        nodes: payload.nodes,
        nps: payload.nps,
        time_ms: payload.time_ms,
        multipv: payload.multipv,
        candidates: payload.candidates,
        displayCandidates: payload.candidates,
        error: null,
      });
    };

    (async () => {
      try {
        for await (const ev of streamAnalyzeLive(
          { position: positionRef.current, multipv, max_depth: maxDepth, reset_game: resetGame },
          ac.signal,
        )) {
          if (cancelled || ac.signal.aborted) break;
          if (ev.type === "error") {
            useLiveAnalysis.getState().set({
              status: "error",
              pending: false,
              error: ev.message ?? "Live analysis failed",
            });
            break;
          }
          if (ev.type === "started") {
            useLiveAnalysis.getState().set({
              status: "searching",
              engine: ev.engine ?? useLiveAnalysis.getState().engine,
            });
            continue;
          }
          if (ev.type === "stopped") {
            const cur = useLiveAnalysis.getState();
            if (cur.positionKey === key && cur.status === "searching") {
              useLiveAnalysis.getState().set({ status: "complete", pending: false });
            }
            continue;
          }
          if (ev.type === "update") {
            const now = performance.now();
            if (now < throttleUntil.current) {
              if (pendingApply.current) clearTimeout(pendingApply.current);
              const delay = throttleUntil.current - now;
              pendingApply.current = setTimeout(() => {
                throttleUntil.current = performance.now() + UI_THROTTLE_MS;
                applyUpdate(ev);
              }, delay);
            } else {
              throttleUntil.current = now + UI_THROTTLE_MS;
              applyUpdate(ev);
            }
          }
        }
      } catch (err) {
        if ((err as Error).name === "AbortError" || cancelled) return;
        useLiveAnalysis.getState().set({
          status: "error",
          pending: false,
          error: (err as Error).message ?? "Live analysis failed",
        });
      }
    })();

    return () => {
      cancelled = true;
      ac.abort();
      if (pendingApply.current) clearTimeout(pendingApply.current);
    };
  }, [enabled, key, multipv, maxDepth, gameVersion]);
}
