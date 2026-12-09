import { Badge, Box, Button, Group, Progress, ScrollArea, Stack, Text, Tooltip } from "@mantine/core";
import { IconPlayerPlay, IconReportAnalytics, IconX } from "@tabler/icons-react";
import { Chess } from "chess.js";
import { useMemo } from "react";
import type { CoachLine, LineStep } from "@/coach/types";
import { CoachPanel } from "@/panels/CoachPanel";
import { CLASS_ORDER, classMeta, type ReviewClass } from "@/review/classifications";
import { EvalGraph } from "@/review/EvalGraph";
import { useGameAnalysis } from "@/state/gameAnalysis";
import { ROOT_ID, useCurrentNode, useGameTree } from "@/state/gameTree";
import { useLinePlayer } from "@/state/linePlayer";
import { useReviewSession } from "@/state/reviewSession";

type MoveAssessment = {
  ply: number;
  primary: string;
  ordinary?: string | null;
  played_san?: string | null;
  played_uci?: string | null;
  mover?: string;
  expected_score_loss?: number | null;
  reason_codes?: string[];
  best_alternative?: {
    san?: string | null;
    uci?: string | null;
    score?: { type: string; value: number };
    pv_san?: string[];
    pv_uci?: string[];
  } | null;
  node_id?: string | null;
  book?: boolean;
  review_verdict?: string | null;
};

type ReviewReport = {
  methodology_version?: string;
  opening?: { name?: string; eco?: string } | null;
  result?: string;
  white?: { accuracy?: number | null; classification_counts?: Record<string, number>; name?: string };
  black?: { accuracy?: number | null; classification_counts?: Record<string, number>; name?: string };
  evidence_coverage?: { classified?: number; unclassified?: number; coverage_ratio?: number | null };
  evaluation_series?: Array<{
    ply: number;
    node_id?: string | null;
    missing?: boolean;
    classification?: string | null;
    evaluation?: { kind: string; display_pawns?: number; mate?: number; cp?: number } | null;
  }>;
  moves?: MoveAssessment[];
  critical_moments?: Array<{
    ply: number;
    classification?: string;
    san?: string | null;
    reason_codes?: string[];
    node_id?: string | null;
  }>;
  limitations?: string[];
};

function buildReviewLine(title: string, startFen: string, ucis: string[], sans?: string[]): CoachLine | null {
  try {
    const chess = new Chess(startFen);
    const steps: LineStep[] = [];
    for (let i = 0; i < ucis.length; i++) {
      const uci = ucis[i];
      const from = uci.slice(0, 2);
      const to = uci.slice(2, 4);
      const promotion = uci.length > 4 ? uci[4] : undefined;
      const move = chess.move({ from, to, promotion });
      if (!move) break;
      steps.push({
        uci,
        san: sans?.[i] ?? move.san,
        fen: chess.fen(),
        state: chess.isCheckmate()
          ? "checkmate"
          : chess.isStalemate()
            ? "stalemate"
            : chess.isInsufficientMaterial()
              ? "insufficient_material"
              : "ongoing",
        in_check: chess.inCheck(),
        winner: chess.isCheckmate() ? (chess.turn() === "w" ? "black" : "white") : null,
      });
    }
    if (!steps.length) return null;
    return { title, start_fen: startFen, steps, provenance: "game_review" };
  } catch {
    return null;
  }
}

function navigateToPly(ply: number) {
  const tree = useGameTree.getState();
  const targetPly = ply + 1;
  let id = ROOT_ID;
  while (true) {
    const node = tree.nodes[id];
    if (!node) break;
    if (node.ply === targetPly) {
      tree.goTo(id);
      return;
    }
    if (!node.children.length) break;
    id = node.children[0];
  }
}

export function GameReviewPanel() {
  const stage = useReviewSession((s) => s.stage);
  if (stage === "interactive") {
    return (
      <Stack gap={0} style={{ height: "100%", minHeight: 0 }}>
        <Group justify="space-between" px="xs" py={6} style={{ borderBottom: "1px solid var(--mantine-color-dark-4)" }}>
          <Text size="xs" c="dimmed">
            Interactive Game Review
          </Text>
          <Group gap={6}>
            <Button size="compact-xs" variant="light" leftSection={<IconReportAnalytics size={14} />} onClick={() => useReviewSession.getState().viewReport()}>
              View Report
            </Button>
            <Button size="compact-xs" variant="subtle" onClick={() => useReviewSession.getState().newReview()}>
              New Review
            </Button>
          </Group>
        </Group>
        <Box style={{ flex: 1, minHeight: 0 }}>
          <CoachPanel reviewMode />
        </Box>
      </Stack>
    );
  }
  return <GameReviewReportView />;
}

function GameReviewReportView() {
  const job = useGameAnalysis((s) => s.job);
  const error = useGameAnalysis((s) => s.error);
  const polling = useGameAnalysis((s) => s.polling);
  const cancel = useGameAnalysis((s) => s.cancel);
  const current = useCurrentNode();
  const headers = useGameTree((s) => s.headers);
  const stage = useReviewSession((s) => s.stage);
  const startInteractive = useReviewSession((s) => s.startInteractive);
  const resumeInteractive = useReviewSession((s) => s.resumeInteractive);
  const openImport = useReviewSession((s) => s.openImport);
  const summaryRequested = useReviewSession((s) => s.summaryRequested);

  const report = (job?.result?.review_report ?? null) as ReviewReport | null;
  const moves = report?.moves ?? [];
  const byPly = useMemo(() => {
    const m = new Map<number, MoveAssessment>();
    for (const mv of moves) m.set(mv.ply, mv);
    return m;
  }, [moves]);

  const selectedPly = current.ply > 0 ? current.ply - 1 : null;
  const selected = selectedPly != null ? byPly.get(selectedPly) : undefined;

  const progress = job?.progress;
  const pct =
    progress?.total_positions && progress.positions_analyzed != null
      ? Math.min(100, Math.round((progress.positions_analyzed / Math.max(1, progress.total_positions)) * 100))
      : job?.status === "completed"
        ? 100
        : 0;

  const running = job?.status === "running" || job?.status === "queued" || polling || stage === "analyzing";
  const hadInteractive = summaryRequested || stage === "report";

  return (
    <Stack className="game-review-panel" gap="sm" style={{ height: "100%", minHeight: 0 }}>
      <Group justify="space-between" wrap="nowrap">
        <Text fw={600} size="sm">
          Game Review
        </Text>
        <Group gap={6}>
          {running ? (
            <Button size="compact-xs" variant="light" color="red" leftSection={<IconX size={14} />} onClick={() => void cancel()}>
              Cancel
            </Button>
          ) : (
            <Button size="compact-xs" variant="subtle" onClick={openImport}>
              New Review
            </Button>
          )}
        </Group>
      </Group>

      {error && (
        <Text size="xs" c="red">
          {error}
        </Text>
      )}

      {running && (
        <Box>
          <Text size="xs" c="dimmed" mb={4}>
            {progress?.stage ?? job?.status ?? "analyzing"}
            {progress?.current_ply != null ? ` · ply ${progress.current_ply}` : ""}
          </Text>
          <Progress value={pct} size="sm" animated />
        </Box>
      )}

      {!report && !running && (
        <Stack gap="xs">
          <Text size="sm" c="dimmed">
            Import a completed game to run deterministic full-game analysis. Live Stockfish above stays independent.
          </Text>
          <Button onClick={openImport}>Import game</Button>
        </Stack>
      )}

      {report && (
        <ScrollArea style={{ flex: 1 }} offsetScrollbars type="auto">
          <Stack gap="md" pr={4}>
            <Overview report={report} headers={headers} />
            <EvalGraph series={report.evaluation_series ?? []} selectedPly={selectedPly} onSelectPly={navigateToPly} />
            <ClassDistribution white={report.white?.classification_counts} black={report.black?.classification_counts} />
            <SelectedMove assessment={selected} />
            <CriticalMoments moments={report.critical_moments ?? []} />
            {report.methodology_version && (
              <Text size="xs" c="dimmed">
                {report.methodology_version}
                {report.evidence_coverage?.coverage_ratio != null
                  ? ` · coverage ${(report.evidence_coverage.coverage_ratio * 100).toFixed(0)}%`
                  : ""}
              </Text>
            )}
            <Stack gap={6} mt="sm">
              {summaryRequested ? (
                <Button size="sm" leftSection={<IconPlayerPlay size={16} />} onClick={resumeInteractive}>
                  Resume Review
                </Button>
              ) : (
                <Button size="sm" leftSection={<IconPlayerPlay size={16} />} onClick={() => void startInteractive()}>
                  Start Review
                </Button>
              )}
              <Text size="xs" c="dimmed">
                Opens interactive study from the game&apos;s initial position with Stockfish and the AI Coach.
                {hadInteractive && !summaryRequested ? "" : ""}
              </Text>
            </Stack>
          </Stack>
        </ScrollArea>
      )}
    </Stack>
  );
}

function Overview({ report, headers }: { report: ReviewReport; headers: Record<string, string> }) {
  const whiteName = headers.White && headers.White !== "?" ? headers.White : report.white?.name || "White";
  const blackName = headers.Black && headers.Black !== "?" ? headers.Black : report.black?.name || "Black";
  return (
    <Box>
      <Text size="xs" mb={4}>
        {whiteName} vs {blackName}
      </Text>
      <Group gap="xs" mb={6}>
        {report.result && report.result !== "*" && <Badge size="sm">{report.result}</Badge>}
        {report.opening?.name && (
          <Text size="xs" c="dimmed" truncate>
            {report.opening.eco ? `${report.opening.eco} · ` : ""}
            {report.opening.name}
          </Text>
        )}
      </Group>
      <Group grow gap="sm">
        <AccuracyCard side="White" accuracy={report.white?.accuracy} />
        <AccuracyCard side="Black" accuracy={report.black?.accuracy} />
      </Group>
    </Box>
  );
}

function AccuracyCard({ side, accuracy }: { side: string; accuracy?: number | null }) {
  return (
    <Box className="review-stat">
      <Text size="xs" c="dimmed">
        {side} accuracy
      </Text>
      <Text fw={700} size="lg">
        {accuracy == null ? "—" : `${accuracy.toFixed(1)}%`}
      </Text>
    </Box>
  );
}

function ClassDistribution({
  white,
  black,
}: {
  white?: Record<string, number>;
  black?: Record<string, number>;
}) {
  return (
    <Box>
      <Text size="xs" fw={600} mb={6}>
        Classifications
      </Text>
      <Stack gap={4}>
        {CLASS_ORDER.map((key) => {
          const meta = classMeta(key);
          const w = white?.[key] ?? 0;
          const b = black?.[key] ?? 0;
          return (
            <Group key={key} gap={8} wrap="nowrap">
              <Text size="xs" w={16} style={{ color: meta.color }} title={meta.label}>
                {meta.glyph}
              </Text>
              <Text size="xs" style={{ flex: 1 }} truncate>
                {meta.label}
              </Text>
              <Text size="xs" c="dimmed">
                W {w}
              </Text>
              <Text size="xs" c="dimmed">
                B {b}
              </Text>
            </Group>
          );
        })}
      </Stack>
    </Box>
  );
}

function SelectedMove({ assessment }: { assessment?: MoveAssessment }) {
  if (!assessment) {
    return (
      <Box>
        <Text size="xs" fw={600} mb={4}>
          Selected move
        </Text>
        <Text size="xs" c="dimmed">
          Select a move in the notation or graph.
        </Text>
      </Box>
    );
  }
  const meta = classMeta(assessment.primary as ReviewClass);
  const alt = assessment.best_alternative;
  return (
    <Box>
      <Text size="xs" fw={600} mb={4}>
        Selected move
      </Text>
      <Group gap={8} mb={4}>
        <Text size="sm" fw={600}>
          {assessment.played_san}
        </Text>
        <Badge size="sm" style={{ background: meta.color, color: "#111" }} variant="filled">
          {meta.glyph} {meta.label}
        </Badge>
      </Group>
      {assessment.expected_score_loss != null && (
        <Text size="xs" c="dimmed">
          Expected-score loss {assessment.expected_score_loss.toFixed(3)}
          {assessment.review_verdict ? ` · ${assessment.review_verdict}` : ""}
        </Text>
      )}
      {assessment.reason_codes && assessment.reason_codes.length > 0 && (
        <Text size="xs" mt={4}>
          {assessment.reason_codes[0].replace(/_/g, " ")}
        </Text>
      )}
      {alt?.san && (
        <Group gap={8} mt={8} align="flex-start">
          <Text size="xs" c="dimmed">
            Best alt {alt.san}
          </Text>
          {alt.pv_uci && alt.pv_uci.length > 0 && (
            <Button
              size="compact-xs"
              variant="subtle"
              onClick={() => {
                const tree = useGameTree.getState();
                const parentId = tree.nodes[tree.currentId]?.parentId ?? tree.currentId;
                const startFen = tree.nodes[parentId]?.fen;
                if (!startFen || !parentId) return;
                const line = buildReviewLine(`Best: ${alt.san}`, startFen, alt.pv_uci!, alt.pv_san);
                if (!line) return;
                useLinePlayer.getState().open(line, parentId);
              }}
            >
              Play line
            </Button>
          )}
        </Group>
      )}
    </Box>
  );
}

function CriticalMoments({ moments }: { moments: NonNullable<ReviewReport["critical_moments"]> }) {
  if (!moments.length) return null;
  return (
    <Box>
      <Text size="xs" fw={600} mb={6}>
        Critical moments
      </Text>
      <Stack gap={4}>
        {moments.slice(0, 12).map((m) => {
          const meta = classMeta(m.classification);
          return (
            <Tooltip key={`${m.ply}-${m.classification}`} label={(m.reason_codes || []).join(", ")} disabled={!m.reason_codes?.length}>
              <Button
                variant="subtle"
                size="compact-xs"
                justify="space-between"
                fullWidth
                onClick={() => navigateToPly(m.ply)}
                styles={{ label: { width: "100%" } }}
              >
                <Group gap={8} wrap="nowrap" justify="space-between" w="100%">
                  <Text size="xs" style={{ color: meta.color }}>
                    {meta.glyph} {m.san ?? `ply ${m.ply}`}
                  </Text>
                  <Text size="xs" c="dimmed">
                    {meta.label}
                  </Text>
                </Group>
              </Button>
            </Tooltip>
          );
        })}
      </Stack>
    </Box>
  );
}
