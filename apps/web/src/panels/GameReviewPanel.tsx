import { Badge, Box, Button, Group, Progress, ScrollArea, Stack, Text, Tooltip } from "@mantine/core";
import { IconChevronRight, IconReportAnalytics, IconX } from "@tabler/icons-react";
import { CoachPanel } from "@/panels/CoachPanel";
import { ClassGlyph } from "@/review/ClassGlyph";
import { CLASS_ORDER, classMeta } from "@/review/classifications";
import { EvalGraph } from "@/review/EvalGraph";
import { useGameAnalysis } from "@/state/gameAnalysis";
import { ROOT_ID, moveNumber, useCurrentNode, useGameTree } from "@/state/gameTree";
import { useReviewSession } from "@/state/reviewSession";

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
  critical_moments?: Array<{
    ply: number;
    classification?: string;
    san?: string | null;
    reason_codes?: string[];
    node_id?: string | null;
  }>;
};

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

function momentLabel(ply: number, san: string | null | undefined, rootFen: string) {
  const { number, white } = moveNumber(rootFen, ply + 1);
  const sn = san ?? `ply ${ply}`;
  return white ? `${number}. ${sn}` : `${number}...${sn}`;
}

function momentSubtitle(m: NonNullable<ReviewReport["critical_moments"]>[number]) {
  const meta = classMeta(m.classification);
  const code = m.reason_codes?.[0]?.replace(/_/g, " ");
  if (code) return code;
  return meta.label;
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
            <Button
              size="compact-xs"
              variant="light"
              leftSection={<IconReportAnalytics size={14} />}
              onClick={() => useReviewSession.getState().viewReport()}
            >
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
  const rootFen = useGameTree((s) => s.nodes[ROOT_ID]?.fen ?? "");
  const stage = useReviewSession((s) => s.stage);
  const startInteractive = useReviewSession((s) => s.startInteractive);
  const resumeInteractive = useReviewSession((s) => s.resumeInteractive);
  const openImport = useReviewSession((s) => s.openImport);
  const reviewStarted = useReviewSession((s) => s.reviewStarted);

  const report = (job?.result?.review_report ?? null) as ReviewReport | null;
  const selectedPly = current.ply > 0 ? current.ply - 1 : null;

  const progress = job?.progress;
  const pct =
    progress?.total_positions && progress.positions_analyzed != null
      ? Math.min(100, Math.round((progress.positions_analyzed / Math.max(1, progress.total_positions)) * 100))
      : job?.status === "completed"
        ? 100
        : 0;

  const running = job?.status === "running" || job?.status === "queued" || polling || stage === "analyzing";

  return (
    <Stack className="game-review-panel" gap="sm" style={{ height: "100%", minHeight: 0 }}>
      <Group justify="space-between" wrap="nowrap">
        <Text fw={600} size="sm">
          Game Review
        </Text>
        <Group gap={6} wrap="nowrap">
          {report?.result && report.result !== "*" && (
            <Badge size="sm" variant="light">
              {report.result}
            </Badge>
          )}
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
            Import a completed game for a deterministic full-game report. Stockfish and the AI Coach appear after you start the review.
          </Text>
          <Button onClick={openImport}>Import game</Button>
        </Stack>
      )}

      {report && (
        <>
          <ScrollArea style={{ flex: 1 }} offsetScrollbars type="auto">
            <Stack gap="md" pr={4}>
              <Overview report={report} />
              <Box>
                <Text size="xs" fw={600} mb={6}>
                  Evaluation graph
                </Text>
                <EvalGraph
                  series={report.evaluation_series ?? []}
                  selectedPly={selectedPly}
                  onSelectPly={navigateToPly}
                  height={56}
                  hideCaption
                  animate
                />
              </Box>
              <ClassDistribution white={report.white?.classification_counts} black={report.black?.classification_counts} />
              <KeyMoments moments={report.critical_moments ?? []} rootFen={rootFen} />
              {report.methodology_version && (
                <Text size="xs" c="dimmed">
                  {report.methodology_version}
                  {report.evidence_coverage?.coverage_ratio != null
                    ? ` · coverage ${(report.evidence_coverage.coverage_ratio * 100).toFixed(0)}%`
                    : ""}
                </Text>
              )}
            </Stack>
          </ScrollArea>
          <Box className="review-start-footer">
            <Button
              fullWidth
              size="md"
              color="teal"
              className="review-start-btn"
              leftSection={<ClassGlyph cls="best" size={22} />}
              onClick={() => void (reviewStarted ? resumeInteractive() : startInteractive())}
            >
              {reviewStarted ? "Resume Review" : "Start Review"}
            </Button>
          </Box>
        </>
      )}
    </Stack>
  );
}

function Overview({ report }: { report: ReviewReport }) {
  return (
    <Box>
      {report.opening?.name && (
        <Text size="xs" c="dimmed" mb={6} truncate>
          {report.opening.eco ? `${report.opening.eco} · ` : ""}
          {report.opening.name}
        </Text>
      )}
      <Group grow gap="sm">
        <AccuracyCard side="White accuracy" accuracy={report.white?.accuracy} />
        <AccuracyCard side="Black accuracy" accuracy={report.black?.accuracy} />
      </Group>
    </Box>
  );
}

function AccuracyCard({ side, accuracy }: { side: string; accuracy?: number | null }) {
  return (
    <Box className="review-stat">
      <Text size="xs" c="dimmed">
        {side}
      </Text>
      <Text fw={700} size="xl">
        {accuracy == null ? "—" : `${accuracy.toFixed(1)}%`}
      </Text>
    </Box>
  );
}

const CLASS_LABELS: Record<string, string> = {
  best: "Best Move",
  book: "Book Move",
};

function sideTotal(counts?: Record<string, number>) {
  if (!counts) return 0;
  return CLASS_ORDER.reduce((sum, key) => sum + (counts[key] ?? 0), 0);
}

function ClassDistribution({
  white,
  black,
}: {
  white?: Record<string, number>;
  black?: Record<string, number>;
}) {
  const wTotal = Math.max(1, sideTotal(white));
  const bTotal = Math.max(1, sideTotal(black));

  return (
    <Box className="review-classifications">
      <div className="review-class-header">
        <Text size="sm" fw={600}>
          White
        </Text>
        <Text size="xs" c="dimmed" ta="center">
          Move classifications
        </Text>
        <Text size="sm" fw={600} ta="right">
          Black
        </Text>
      </div>
      <div className="review-class-bars">
        {CLASS_ORDER.map((key) => {
          const meta = classMeta(key);
          const w = white?.[key] ?? 0;
          const b = black?.[key] ?? 0;
          // Ratio of that side's moves that belong to this class.
          const wPct = (w / wTotal) * 100;
          const bPct = (b / bTotal) * 100;
          const label = CLASS_LABELS[key] ?? meta.label;
          return (
            <div key={key} className="review-class-bar-row" title={label}>
              <span className="review-class-count">{w}</span>
              <div className="review-class-bar-track review-class-bar-track--w">
                {w > 0 && (
                  <div className="review-class-bar-fill" style={{ width: `${wPct}%`, background: meta.color }} />
                )}
              </div>
              <div className="review-class-center">
                <ClassGlyph cls={key} />
                <span className="review-class-name">{label}</span>
              </div>
              <div className="review-class-bar-track review-class-bar-track--b">
                {b > 0 && (
                  <div className="review-class-bar-fill" style={{ width: `${bPct}%`, background: meta.color }} />
                )}
              </div>
              <span className="review-class-count review-class-count--r">{b}</span>
            </div>
          );
        })}
      </div>
    </Box>
  );
}

function KeyMoments({
  moments,
  rootFen,
}: {
  moments: NonNullable<ReviewReport["critical_moments"]>;
  rootFen: string;
}) {
  if (!moments.length) return null;
  return (
    <Box>
      <Text size="xs" fw={600} mb={6}>
        Key moments
      </Text>
      <Stack gap={6}>
        {moments.slice(0, 8).map((m) => (
            <Tooltip key={`${m.ply}-${m.classification}`} label={(m.reason_codes || []).join(", ")} disabled={!m.reason_codes?.length}>
              <Box
                className="review-key-moment"
                onClick={() => navigateToPly(m.ply)}
                role="button"
                tabIndex={0}
                onKeyDown={(e) => e.key === "Enter" && navigateToPly(m.ply)}
              >
                <Group justify="space-between" wrap="nowrap" gap={8}>
                  <Group gap={8} wrap="nowrap" style={{ flex: 1, minWidth: 0 }}>
                    <ClassGlyph cls={m.classification} size={20} />
                    <Box style={{ minWidth: 0 }}>
                      <Text size="sm" fw={500} truncate>
                        {momentLabel(m.ply, m.san, rootFen)}
                      </Text>
                      <Text size="xs" c="dimmed" truncate>
                        {momentSubtitle(m)}
                      </Text>
                    </Box>
                  </Group>
                  <IconChevronRight size={16} color="var(--mantine-color-dimmed)" />
                </Group>
              </Box>
            </Tooltip>
          ))}
      </Stack>
    </Box>
  );
}