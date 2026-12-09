/**
 * Drive continuous interactive Stockfish analysis for the current board position.
 * Aborts the prior SSE session on position / multipv / max-depth / engine-off changes.
 * Rejects stale updates by position key + generation.
 * Retries automatically when the chess engine is offline or the stream fails —
 * no page refresh required once the engine comes back.
 */
import { useEffect, useRef } from "react";
import type { PositionRef } from "@schema";
import { streamAnalyzeLive, livePositionKey } from "@/api/liveAnalysis";
import { useLiveAnalysis } from "@/state/liveAnalysis";
import { useGameTree } from "@/state/gameTree";
import { useUi } from "@/state/ui";

const UI_THROTTLE_MS = 80;
const RETRY_BASE_MS = 800;
const RETRY_MAX_MS = 6000;

function retryDelay(attempt: number): number {
  const exp = Math.min(RETRY_MAX_MS, RETRY_BASE_MS * 2 ** Math.max(0, attempt - 1));
  return exp + Math.floor(Math.random() * 200);
}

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

    const resetGame = lastGameVersion.current !== null && lastGameVersion.current !== gameVersion;
    lastGameVersion.current = gameVersion;

    useLiveAnalysis.getState().resetForPosition(key);

    let cancelled = false;
    let ac: AbortController | null = null;
    let retryTimer: ReturnType<typeof setTimeout> | null = null;
    let lastGen = 0;
    let attempt = 0;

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

    const sleep = (ms: number) =>
      new Promise<void>((resolve) => {
        retryTimer = setTimeout(() => {
          retryTimer = null;
          resolve();
        }, ms);
      });

    const markWaiting = (message: string) => {
      if (cancelled) return;
      const cur = useLiveAnalysis.getState();
      if (cur.positionKey !== key) return;
      useLiveAnalysis.getState().set({
        status: "connecting",
        pending: true,
        error: message,
      });
    };

    (async () => {
      while (!cancelled) {
        ac = new AbortController();
        let sawUpdate = false;
        let terminalComplete = false;
        try {
          if (attempt > 0) {
            markWaiting("Waiting for Stockfish…");
          }
          for await (const ev of streamAnalyzeLive(
            { position: positionRef.current, multipv, max_depth: maxDepth, reset_game: resetGame && attempt === 0 },
            ac.signal,
          )) {
            if (cancelled || ac.signal.aborted) break;
            if (ev.type === "error") {
              markWaiting(ev.message ?? "Engine unavailable — retrying…");
              break;
            }
            if (ev.type === "started") {
              attempt = 0;
              useLiveAnalysis.getState().set({
                status: "searching",
                pending: true,
                engine: ev.engine ?? useLiveAnalysis.getState().engine,
                error: null,
              });
              continue;
            }
            if (ev.type === "stopped") {
              const cur = useLiveAnalysis.getState();
              if (cur.positionKey === key && (cur.status === "searching" || cur.status === "connecting")) {
                useLiveAnalysis.getState().set({ status: "complete", pending: false, error: null });
                terminalComplete = true;
              }
              continue;
            }
            if (ev.type === "update") {
              sawUpdate = true;
              attempt = 0;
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
          if (cancelled || ac.signal.aborted) break;
          // Finite-depth search finished cleanly — stay complete until inputs change.
          if (terminalComplete || sawUpdate) break;
          // Connected but got nothing useful (engine wedged / empty stream) — retry.
          attempt += 1;
          markWaiting("Waiting for Stockfish…");
          await sleep(retryDelay(attempt));
        } catch (err) {
          if ((err as Error).name === "AbortError" || cancelled) break;
          attempt += 1;
          markWaiting((err as Error).message || "Chess engine offline — retrying…");
          await sleep(retryDelay(attempt));
        } finally {
          ac = null;
        }
      }
    })();

    return () => {
      cancelled = true;
      ac?.abort();
      if (retryTimer) clearTimeout(retryTimer);
      if (pendingApply.current) clearTimeout(pendingApply.current);
    };
  }, [enabled, key, multipv, maxDepth, gameVersion]);
}
