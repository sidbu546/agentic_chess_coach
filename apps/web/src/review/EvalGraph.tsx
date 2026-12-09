import { Box, Text } from "@mantine/core";
import { useEffect, useId, useMemo, useRef, useState } from "react";
import { classMeta } from "./classifications";

export interface EvalPoint {
  ply: number;
  node_id?: string | null;
  missing?: boolean;
  classification?: string | null;
  evaluation?: {
    kind: string;
    display_pawns?: number;
    mate?: number;
    cp?: number;
  } | null;
}

interface Props {
  series: EvalPoint[];
  selectedPly: number | null;
  onSelectPly: (ply: number) => void;
  height?: number;
  hideCaption?: boolean;
  /** Chess.com-style left→right playback of the eval area. */
  animate?: boolean;
}

const W = 320;
const H = 56;
const PAD_X = 2;
const PAD_Y = 2;
const MAX_PAWNS = 6;
const REVEAL_MS = 1400;

function pawnsOf(p: EvalPoint): number | null {
  if (p.missing) return null;
  const ev = p.evaluation;
  if (!ev) return null;
  if (ev.kind === "mate" && ev.mate != null) {
    return ev.mate > 0 ? MAX_PAWNS : -MAX_PAWNS;
  }
  if (ev.display_pawns != null) return Math.max(-MAX_PAWNS, Math.min(MAX_PAWNS, ev.display_pawns));
  if (ev.cp != null) return Math.max(-MAX_PAWNS, Math.min(MAX_PAWNS, ev.cp / 100));
  return null;
}

function easeOutCubic(t: number) {
  return 1 - (1 - t) ** 3;
}

export function EvalGraph({
  series,
  selectedPly,
  onSelectPly,
  height = H,
  hideCaption,
  animate = true,
}: Props) {
  const clipId = useId().replace(/:/g, "");
  const [playhead, setPlayhead] = useState(animate ? 0 : W);
  const raf = useRef(0);

  useEffect(() => {
    cancelAnimationFrame(raf.current);
    if (!animate || series.length === 0) {
      setPlayhead(W);
      return;
    }
    setPlayhead(0);
    const start = performance.now();
    const tick = (now: number) => {
      const t = Math.min(1, (now - start) / REVEAL_MS);
      setPlayhead(easeOutCubic(t) * W);
      if (t < 1) raf.current = requestAnimationFrame(tick);
    };
    raf.current = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(raf.current);
  }, [animate, series]);

  const { whiteFill, points, zeroY, left, right } = useMemo(() => {
    const left = PAD_X;
    const right = W - PAD_X;
    const top = PAD_Y;
    const bottom = height - PAD_Y;
    const innerW = right - left;
    const innerH = bottom - top;
    const zeroY = top + innerH / 2;
    const n = Math.max(series.length - 1, 1);

    const pts = series.map((p, i) => {
      const x = left + (i / n) * innerW;
      const pawns = pawnsOf(p);
      const y = pawns == null ? null : zeroY - (pawns / MAX_PAWNS) * (innerH / 2);
      return { ...p, x, y, pawns };
    });

    const drawn = pts.filter((p): p is (typeof pts)[number] & { y: number } => p.y != null);
    if (drawn.length === 0) {
      return { whiteFill: "", points: pts, zeroY, left, right };
    }

    const curve = drawn.map((p, i) => `${i === 0 ? "M" : "L"}${p.x.toFixed(2)},${p.y.toFixed(2)}`).join(" ");
    const first = drawn[0];
    const last = drawn[drawn.length - 1];
    const whiteFill = `${curve} L${last.x.toFixed(2)},${bottom} L${first.x.toFixed(2)},${bottom} Z`;

    return { whiteFill, points: pts, zeroY, left, right };
  }, [series, height]);

  const pickPly = (clientX: number, svg: SVGSVGElement) => {
    const rect = svg.getBoundingClientRect();
    const x = ((clientX - rect.left) / rect.width) * W;
    let best = points[0];
    let bestDist = Infinity;
    for (const p of points) {
      if (p.y == null) continue;
      const d = Math.abs(p.x - x);
      if (d < bestDist) {
        bestDist = d;
        best = p;
      }
    }
    if (best) onSelectPly(best.ply);
  };

  const done = playhead >= W - 0.5;

  return (
    <Box className="eval-graph" style={{ width: "100%" }}>
      <svg
        viewBox={`0 0 ${W} ${height}`}
        width="100%"
        height={height}
        role="img"
        aria-label="Game evaluation graph"
        className="eval-graph-svg"
        style={{ display: "block", cursor: "pointer" }}
        onClick={(e) => pickPly(e.clientX, e.currentTarget)}
      >
        <defs>
          <clipPath id={`${clipId}-round`}>
            <rect x={0} y={0} width={W} height={height} rx={8} ry={8} />
          </clipPath>
          {/* Only the portion left of the playhead is visible — fills paint as the line advances. */}
          <clipPath id={`${clipId}-play`}>
            <rect x={0} y={0} width={Math.max(0, playhead)} height={height} />
          </clipPath>
        </defs>

        <g clipPath={`url(#${clipId}-round)`}>
          {/* Unrevealed / Black base */}
          <rect x={0} y={0} width={W} height={height} fill="#2a2e33" />

          <g clipPath={`url(#${clipId}-play)`}>
            {whiteFill && <path d={whiteFill} fill="#e8e6e3" />}
            <line x1={left} x2={right} y1={zeroY} y2={zeroY} stroke="rgba(128,128,128,0.4)" strokeWidth={1} />
            {points.map((p) => {
              if (p.y == null || p.x > playhead + 1) return null;
              const meta = classMeta(p.classification);
              const selected = selectedPly === p.ply;
              const notable =
                p.classification &&
                !["best", "excellent", "good", "book"].includes(String(p.classification).toLowerCase());
              const r = selected ? 3.8 : notable ? 2.8 : 1.8;
              return (
                <circle
                  key={p.ply}
                  cx={p.x}
                  cy={p.y}
                  r={r}
                  fill={meta.color}
                  stroke={selected ? "#fff" : "rgba(0,0,0,0.35)"}
                  strokeWidth={selected ? 1.2 : 0.5}
                  onClick={(e) => {
                    e.stopPropagation();
                    onSelectPly(p.ply);
                  }}
                >
                  <title>
                    Ply {p.ply}
                    {p.evaluation?.kind === "mate"
                      ? ` · Mate ${p.evaluation.mate}`
                      : p.pawns != null
                        ? ` · ${p.pawns >= 0 ? "+" : ""}${p.pawns.toFixed(2)}`
                        : ""}
                    {p.classification ? ` · ${meta.label}` : ""}
                  </title>
                </circle>
              );
            })}
          </g>

          {/* Moving vertical playhead while revealing */}
          {!done && playhead > 0 && (
            <line
              x1={playhead}
              x2={playhead}
              y1={0}
              y2={height}
              stroke="rgba(255,255,255,0.55)"
              strokeWidth={1.5}
              pointerEvents="none"
            />
          )}
        </g>

        <rect
          x={0.5}
          y={0.5}
          width={W - 1}
          height={height - 1}
          rx={8}
          ry={8}
          fill="none"
          stroke="rgba(255,255,255,0.1)"
          strokeWidth={1}
          pointerEvents="none"
        />
      </svg>
      {!hideCaption && (
        <Text size="xs" c="dimmed" mt={4}>
          White below · Black above · click to navigate
        </Text>
      )}
    </Box>
  );
}
