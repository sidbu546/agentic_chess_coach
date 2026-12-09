import { Box, Text } from "@mantine/core";
import { useMemo } from "react";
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
}

const W = 320;
const H = 96;
const PAD = 4;

export function EvalGraph({ series, selectedPly, onSelectPly, height = H }: Props) {
  const { path, points, zeroY } = useMemo(() => {
    const innerW = W - PAD * 2;
    const innerH = height - PAD * 2;
    const zeroY = PAD + innerH / 2;
    const n = Math.max(series.length - 1, 1);
    const pts = series.map((p, i) => {
      const x = PAD + (i / n) * innerW;
      const pawns = p.evaluation?.display_pawns;
      const y =
        pawns == null
          ? null
          : PAD + innerH / 2 - (Math.max(-10, Math.min(10, pawns)) / 10) * (innerH / 2);
      return { ...p, x, y };
    });
    const d = pts
      .filter((p) => p.y != null)
      .map((p, i) => `${i === 0 ? "M" : "L"}${p.x.toFixed(1)},${(p.y as number).toFixed(1)}`)
      .join(" ");
    return { path: d, points: pts, zeroY };
  }, [series, height]);

  return (
    <Box className="eval-graph" style={{ width: "100%" }}>
      <svg
        viewBox={`0 0 ${W} ${height}`}
        width="100%"
        height={height}
        role="img"
        aria-label="Game evaluation graph"
        style={{ display: "block", cursor: "pointer" }}
      >
        <rect x={0} y={0} width={W} height={height} fill="var(--mantine-color-dark-7)" rx={4} />
        <line x1={PAD} x2={W - PAD} y1={zeroY} y2={zeroY} stroke="var(--mantine-color-dark-3)" strokeWidth={1} />
        {path && <path d={path} fill="none" stroke="var(--mantine-color-gray-3)" strokeWidth={1.5} />}
        {points.map((p) => {
          if (p.y == null) return null;
          const meta = classMeta(p.classification);
          const selected = selectedPly === p.ply;
          return (
            <circle
              key={p.ply}
              cx={p.x}
              cy={p.y}
              r={selected ? 4.5 : 2.5}
              fill={meta.color}
              stroke={selected ? "#fff" : "none"}
              strokeWidth={selected ? 1.5 : 0}
              onClick={(e) => {
                e.stopPropagation();
                onSelectPly(p.ply);
              }}
            >
              <title>
                Ply {p.ply}
                {p.evaluation?.kind === "mate"
                  ? ` · Mate ${p.evaluation.mate}`
                  : p.evaluation?.cp != null
                    ? ` · ${(p.evaluation.cp / 100).toFixed(2)}`
                    : ""}
                {p.classification ? ` · ${meta.label}` : ""}
              </title>
            </circle>
          );
        })}
      </svg>
      <Text size="xs" c="dimmed" mt={4}>
        White-relative eval · click to navigate · missing points omitted
      </Text>
    </Box>
  );
}
