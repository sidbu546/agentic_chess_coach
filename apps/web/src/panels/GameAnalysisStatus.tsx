import { Badge, Group, Text, UnstyledButton } from "@mantine/core";
import { useGameAnalysis } from "@/state/gameAnalysis";

/** Minimal Phase 9A diagnostic strip — not a Game Review UI. */
export function GameAnalysisStatus() {
  const job = useGameAnalysis((s) => s.job);
  const error = useGameAnalysis((s) => s.error);
  const cancel = useGameAnalysis((s) => s.cancel);
  const clear = useGameAnalysis((s) => s.clear);
  if (!job && !error) return null;

  const progress = job?.progress;
  const label =
    job == null
      ? null
      : job.status === "running" || job.status === "queued"
        ? `${progress?.stage ?? job.status}: ${progress?.positions_analyzed ?? 0}/${progress?.total_positions ?? "?"}`
        : `${job.status}${job.result ? ` · ${job.result.ply_count} plies` : ""}`;

  return (
    <Group className="game-analysis-status" gap="xs" wrap="nowrap" justify="space-between" px="xs" py={4}>
      <Group gap={6} wrap="nowrap" miw={0} style={{ overflow: "hidden" }}>
        <Badge size="xs" variant="light" color={job?.status === "failed" ? "red" : "gray"}>
          Game scan
        </Badge>
        <Text size="xs" c="dimmed" truncate>
          {error ?? label}
        </Text>
      </Group>
      <Group gap={4} wrap="nowrap">
        {(job?.status === "queued" || job?.status === "running") && (
          <UnstyledButton className="game-analysis-action" onClick={() => void cancel()}>
            <Text size="xs">Cancel</Text>
          </UnstyledButton>
        )}
        <UnstyledButton className="game-analysis-action" onClick={() => clear()}>
          <Text size="xs">Dismiss</Text>
        </UnstyledButton>
      </Group>
    </Group>
  );
}
