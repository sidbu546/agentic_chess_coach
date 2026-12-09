import { Badge, Box, Group, Loader, Select, Switch, Text, Tooltip } from "@mantine/core";
import { IconFlask } from "@tabler/icons-react";
import type { CandidateLine } from "@schema";
import { formatScore } from "@/lib/chess";
import { engineShapes, lineShapes } from "@/lib/shapes";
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

  const engine = live.engine;
  const isMock = engine?.name === "mock";
  const turn = (node.fen.split(" ")[1] === "b" ? "black" : "white") as "white" | "black";
  const connecting = engineOn && (live.status === "connecting" || (live.pending && live.candidates.length === 0));
  const searching = engineOn && (live.status === "searching" || live.status === "connecting" || live.pending);
  const waitingForEngine = connecting || (engineOn && live.candidates.length === 0 && live.status !== "complete");
  const hoverLine = (line: CandidateLine) => {
    if (showFullPv) set({ hoverShapes: lineShapes(line.pv.map((m) => m.uci)) });
    else set({ hoverShapes: engineShapes([line], turn) });
  };
  const unhover = () => set({ hoverShapes: [] });

  return (
    <Box className="engine-panel-inner">
      <Group className="panel-header engine-header" justify="space-between" wrap="nowrap" gap="xs" miw={0}>
        <Group gap="xs" wrap="nowrap" miw={0} style={{ flex: "1 1 auto", overflow: "hidden" }}>
          <Switch
            checked={engineOn}
            onChange={(e) => set({ engineOn: e.currentTarget.checked })}
            label="Engine"
            size="sm"
          />
          {engine && !waitingForEngine && (
            <Tooltip label={isMock ? "Mock engine" : `${engine.name} ${engine.version}`}>
              <Badge
                variant="light"
                color={isMock ? "orange" : "teal"}
                leftSection={isMock ? <IconFlask size={12} /> : undefined}
                size="sm"
                className="engine-name-badge"
              >
                {isMock ? "mock" : engine.name}
              </Badge>
            </Tooltip>
          )}
          {waitingForEngine && (
            <Badge variant="light" color="gray" size="sm" leftSection={<Loader size={10} />}>
              Loading
            </Badge>
          )}
          {searching && !waitingForEngine && <Loader size="xs" />}
        </Group>
        <Group gap={6} wrap="nowrap" style={{ flexShrink: 0 }}>
          <Select
            aria-label="Max search depth"
            size="xs"
            w={92}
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
          <Select
            aria-label="Number of lines"
            size="xs"
            w={78}
            data={[
              { value: "1", label: "1 line" },
              { value: "2", label: "2 lines" },
              { value: "3", label: "3 lines" },
              { value: "4", label: "4 lines" },
              { value: "5", label: "5 lines" },
            ]}
            value={String(multipv)}
            onChange={(v) => v && set({ multipv: Number(v) })}
            allowDeselect={false}
          />
        </Group>
      </Group>

      <Box className="engine-body">
        {engineOn && live.error && live.status === "error" && (
          <ApiErrorAlert error={{ message: live.error, code: "http" }} />
        )}

        {engineOn && (
          <Box className="engine-lines">
            {live.candidates.length === 0 && (
              <Group gap="xs" align="center" py={4}>
                {(searching || connecting) && <Loader size="xs" />}
                <Text size="sm" c="dimmed">
                  {live.status === "complete"
                    ? "No moves: the game is over."
                    : connecting || searching
                      ? live.error || "Connecting to Stockfish…"
                      : "Waiting for Stockfish…"}
                </Text>
              </Group>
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
          </Box>
        )}

        {!engineOn && (
          <Text size="sm" c="dimmed">
            Engine analysis is off.
          </Text>
        )}
      </Box>
    </Box>
  );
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
    <Group className="engine-line" gap={8} wrap="nowrap" align="center" onMouseEnter={onHover} onMouseLeave={onLeave}>
      <Box className={`score-chip ${white ? "score-white" : "score-black"}`}>{formatScore(line.score)}</Box>
      <Text size="sm" className="pv" title={line.pv.map((m) => m.san).join(" ")}>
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
