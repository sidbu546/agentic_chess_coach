import { Badge, Box, Collapse, Group, Loader, ScrollArea, SegmentedControl, Select, Stack, Switch, Text, Tooltip, UnstyledButton } from "@mantine/core";
import { IconChevronDown, IconChevronRight, IconFlask } from "@tabler/icons-react";
import { useState } from "react";
import type { CandidateLine } from "@schema";
import { usePositionInfo } from "@/api/hooks";
import { formatScore } from "@/lib/chess";
import { describeFact } from "@/lib/describe";
import { engineShapes, factShapes, lineShapes } from "@/lib/shapes";
import { playLine } from "@/state/actions";
import { moveNumber, ROOT_ID, useCurrentNode, useGameTree } from "@/state/gameTree";
import { useLiveAnalysis } from "@/state/liveAnalysis";
import { useSettings } from "@/state/settings";
import { useUi } from "@/state/ui";
import { ApiErrorAlert } from "./AnalysisPanel";

/** Compact continuous Stockfish panel (En Croissant–style lines). */
export function EnginePanel() {
  const node = useCurrentNode();
  const rootFen = useGameTree((s) => s.nodes[ROOT_ID].fen);
  const { engineOn, multipv, depth, set } = useUi();
  const showFullPv = useSettings((s) => s.showFullEnginePvArrows);
  const live = useLiveAnalysis();
  const info = usePositionInfo(node.position);
  const [factsOpen, setFactsOpen] = useState(false);

  const engine = live.engine;
  const isMock = engine?.name === "mock";
  const turn = (node.fen.split(" ")[1] === "b" ? "black" : "white") as "white" | "black";
  const searching = engineOn && (live.status === "searching" || live.status === "connecting" || live.pending);
  const hoverShapes = (shapes: ReturnType<typeof lineShapes>) => set({ hoverShapes: shapes });
  const hoverLine = (line: CandidateLine) => {
    if (showFullPv) set({ hoverShapes: lineShapes(line.pv.map((m) => m.uci)) });
    else set({ hoverShapes: engineShapes([line], turn) });
  };
  const unhover = () => set({ hoverShapes: [] });

  return (
    <Box className="engine-panel-inner">
      <Group className="panel-header engine-header" justify="space-between" wrap="nowrap" gap="xs">
        <Group gap="xs" wrap="nowrap">
          <Switch
            checked={engineOn}
            onChange={(e) => set({ engineOn: e.currentTarget.checked })}
            label="Engine"
            size="sm"
          />
          {engine && (
            <Tooltip label={isMock ? "Mock engine" : `${engine.name} ${engine.version}`}>
              <Badge variant="light" color={isMock ? "orange" : "teal"} leftSection={isMock ? <IconFlask size={12} /> : undefined} size="sm">
                {isMock ? "mock" : engine.name}
              </Badge>
            </Tooltip>
          )}
          {searching && <Loader size="xs" />}
          {live.pending && engineOn && (
            <Text size="xs" c="dimmed">
              updating…
            </Text>
          )}
        </Group>
        <Group gap={6} wrap="nowrap">
          <Select
            aria-label="Max search depth"
            size="xs"
            w={100}
            data={[
              { value: "18", label: "depth 18" },
              { value: "22", label: "depth 22" },
              { value: "30", label: "depth 30" },
              { value: "40", label: "depth 40" },
              { value: "99", label: "infinite" },
            ]}
            value={String(depth)}
            onChange={(v) => v && set({ depth: Number(v) })}
            allowDeselect={false}
          />
          <SegmentedControl
            aria-label="Number of lines"
            size="xs"
            data={["1", "2", "3", "4", "5"]}
            value={String(multipv)}
            onChange={(v) => set({ multipv: Number(v) })}
          />
        </Group>
      </Group>

      <ScrollArea className="engine-scroll" type="auto" offsetScrollbars>
        <Stack gap="sm" p="xs">
          {engineOn && live.error && <ApiErrorAlert error={{ message: live.error, code: "http" }} />}

          {engineOn && (
            <Box className="engine-lines">
              {live.candidates.length === 0 && !searching && (
                <Text size="sm" c="dimmed">
                  {live.status === "complete" ? "No moves: the game is over." : "Waiting for Stockfish…"}
                </Text>
              )}
              {live.candidates.map((c) => (
                <EngineLine
                  key={c.rank}
                  line={c}
                  startPly={node.ply}
                  rootFen={rootFen}
                  onHover={() => hoverLine(c)}
                  onLeave={unhover}
                />
              ))}
              {(live.depth > 0 || live.nodes > 0) && (
                <Text size="xs" c="dimmed" mt={4} className="engine-stats">
                  {[
                    `depth ${live.depth}${live.seldepth > live.depth ? `/${live.seldepth}` : ""}`,
                    `${live.nodes.toLocaleString()} nodes`,
                    live.nps > 0 ? `${(live.nps / 1000).toFixed(0)}k nps` : null,
                    live.time_ms > 0 ? `${(live.time_ms / 1000).toFixed(1)}s` : null,
                  ]
                    .filter(Boolean)
                    .join(" · ")}
                </Text>
              )}
            </Box>
          )}

          {!engineOn && (
            <Text size="sm" c="dimmed">
              Engine analysis is off.
            </Text>
          )}

          <UnstyledButton className="facts-toggle" onClick={() => setFactsOpen((v) => !v)}>
            <Group gap={4}>
              {factsOpen ? <IconChevronDown size={14} /> : <IconChevronRight size={14} />}
              <Text size="xs" c="dimmed" fw={600}>
                Position facts
              </Text>
            </Group>
          </UnstyledButton>
          <Collapse expanded={factsOpen}>
            <Stack gap={4}>
              {info.data?.data.facts.length === 0 && (
                <Text size="sm" c="dimmed">
                  No pins, checks, x-rays, hanging pieces or open files.
                </Text>
              )}
              {info.data?.data.facts.map((f, i) => {
                const d = describeFact(f);
                if (!d) return null;
                return (
                  <Box key={i} className="fact-row" onMouseEnter={() => hoverShapes(factShapes(f))} onMouseLeave={unhover}>
                    <Badge size="xs" variant="light" color={factColor(f.kind)} mr={8}>
                      {d.title}
                    </Badge>
                    <Text span size="sm">
                      {d.detail}
                    </Text>
                  </Box>
                );
              })}
            </Stack>
          </Collapse>
        </Stack>
      </ScrollArea>
    </Box>
  );
}

function factColor(kind: string) {
  return kind === "check" || kind === "hanging" ? "red" : kind === "pin" ? "yellow" : kind === "xray" ? "blue" : "green";
}

function EngineLine({
  line,
  startPly,
  rootFen,
  onHover,
  onLeave,
}: {
  line: CandidateLine;
  startPly: number;
  rootFen: string;
  onHover: () => void;
  onLeave: () => void;
}) {
  const white = line.score.type === "mate" ? line.score.value > 0 : line.score.value >= 0;
  return (
    <Group className="engine-line" gap={8} wrap="nowrap" align="flex-start" onMouseEnter={onHover} onMouseLeave={onLeave}>
      <Box className={`score-chip ${white ? "score-white" : "score-black"}`}>{formatScore(line.score)}</Box>
      <Text size="sm" className="pv">
        {line.pv.map((m, i) => {
          const mn = moveNumber(rootFen, startPly + i + 1);
          return (
            <span key={i}>
              {(mn.white || i === 0) && (
                <span className="move-number">
                  {mn.number}
                  {mn.white ? "." : "..."}
                </span>
              )}
              <button type="button" className="pv-move" onClick={() => playLine(line.pv.slice(0, i + 1).map((x) => x.uci))}>
                {m.san}
              </button>{" "}
            </span>
          );
        })}
      </Text>
    </Group>
  );
}
