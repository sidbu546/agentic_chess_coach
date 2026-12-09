import { useDebouncedValue } from "@mantine/hooks";
import { useRef } from "react";
import type { AnalyzeResponse, OpeningContextResponse, PositionRef, PositionResponse } from "@schema";
import { useUi } from "@/state/ui";
import { chessApi, positionKey, type WithSource } from "./chessApi";
import { useQuery } from "./useQuery";

/** Status, legal moves, material and facts for a position (rules endpoint: fast, no engine). */
export function usePositionInfo(position: PositionRef) {
  const key = `position:${positionKey(position)}`;
  return useQuery<WithSource<PositionResponse>>(key, () => chessApi.position({ position, include: { legal_moves: true, facts: true, pieces: false } }),
  );
}

/** Engine analysis for a position, debounced so scrubbing through a game doesn't queue searches. */
export function useAnalysis(position: PositionRef) {
  const engineOn = useUi((s) => s.engineOn);
  const multipv = useUi((s) => s.multipv);
  const depth = useUi((s) => s.depth);
  const raw = engineOn ? `analyze:${multipv}:${depth}:${positionKey(position)}` : null;
  const [key] = useDebouncedValue(raw, 200);
  const settledKey = key === raw ? key : null;
  const q = useQuery<WithSource<AnalyzeResponse>>(settledKey, () =>
    chessApi.analyze({ position, limits: { depth, multipv } }),
  );
  return { ...q, loading: q.loading || (raw !== null && settledKey === null) };
}

type OpeningIdentity = {
  exact?: Array<{ name?: string; eco?: string }>;
  last_historical?: { name?: string; eco?: string } | null;
};

type OpeningTitle = { title: string; eco: string | null };

/** Catalog opening title for the notation header (opening table / position hash). */
export function useOpeningTitle(position: PositionRef, sans: string[], ply: number, gameVersion = 0) {
  // Keep the last shown label so navigation never blanks the header while a lookup is in flight.
  // Sticky is scoped to gameVersion so a prior game (e.g. Sicilian) cannot label a new import.
  const sticky = useRef<{ gameVersion: number; title: OpeningTitle }>({
    gameVersion,
    title: { title: "Starting Position", eco: null },
  });

  if (sticky.current.gameVersion !== gameVersion) {
    sticky.current = { gameVersion, title: { title: ply === 0 ? "Starting Position" : "…", eco: null } };
  }

  if (ply === 0) {
    sticky.current.title = { title: "Starting Position", eco: null };
  }

  const key = ply === 0 ? null : `opening:v${gameVersion}:${positionKey(position)}|${sans.join(" ")}`;
  const q = useQuery<WithSource<OpeningContextResponse>>(key, () =>
    chessApi.openingContext({
      position,
      sans,
      projection: "opening_identification",
      execution_path: "direct_lookup",
      include_trajectories: false,
    }),
  );

  if (ply === 0) return { ...sticky.current.title, loading: false };

  const identity = (q.data?.data.package as { identity?: OpeningIdentity } | undefined)?.identity;
  const exact = identity?.exact?.[0];
  const hist = identity?.last_historical ?? undefined;
  const resolved = exact?.name || hist?.name;
  if (resolved) {
    sticky.current.title = { title: resolved, eco: exact?.eco || hist?.eco || null };
    return { ...sticky.current.title, loading: false };
  }
  if (!q.loading && q.data) {
    sticky.current.title = { title: "Unknown opening", eco: null };
    return { ...sticky.current.title, loading: false };
  }
  // Still fetching: keep the previous title for this game only (no flicker / "…").
  return { ...sticky.current.title, loading: true };
}
