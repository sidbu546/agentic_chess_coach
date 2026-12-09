import { Badge, Box, Button, Group, Select, Stack, Text, Textarea, Tooltip } from "@mantine/core";
import { IconPlayerPlay, IconX } from "@tabler/icons-react";
import { useMemo, useState } from "react";
import { askCoach } from "@/coach/coachApi";
import { playerId, sessionId, useCoach } from "@/coach/coachStore";
import type { CoachRequest } from "@/coach/types";
import { useGameAnalysis } from "@/state/gameAnalysis";
import { useGameExplanations } from "@/state/gameExplanations";
import { useGameTree } from "@/state/gameTree";
import { useLinePlayer } from "@/state/linePlayer";
import { applyWorkspaceActions } from "@/state/workspaceActions";
import { useUi } from "@/state/ui";

type Moment = {
  moment_id: string;
  ply: number;
  san?: string | null;
  classification_label?: string | null;
  investigation_question?: string;
  findings?: Array<{ text?: string; mechanism?: string | null; why_it_matters?: string | null }>;
  alternatives?: Array<{ san?: string; pv_san?: string[]; note?: string }>;
  classification_discrepancy?: { note?: string; support?: string } | null;
  uncertainty?: string[];
};

export function GameExplanationsPanel() {
  const job = useGameExplanations((s) => s.job);
  const error = useGameExplanations((s) => s.error);
  const busy = useGameExplanations((s) => s.busy);
  const perspective = useGameExplanations((s) => s.perspective);
  const setPerspective = useGameExplanations((s) => s.setPerspective);
  const selectedMomentId = useGameExplanations((s) => s.selectedMomentId);
  const selectMoment = useGameExplanations((s) => s.selectMoment);
  const start = useGameExplanations((s) => s.start);
  const cancel = useGameExplanations((s) => s.cancel);
  const explanationId = useGameExplanations((s) => s.explanationId);
  const reviewReady = Boolean(useGameAnalysis((s) => s.job?.result?.review_report));
  const art = (job?.artifact ?? null) as Record<string, any> | null;
  const moments = (art?.selected_moments || []) as Moment[];
  const selected = moments.find((m) => m.moment_id === selectedMomentId) || moments[0] || null;

  const [followUp, setFollowUp] = useState("");
  const [asking, setAsking] = useState(false);
  const [followAnswer, setFollowAnswer] = useState<string | null>(null);

  const status = art?.status || job?.status || "idle";
  const lessons = (art?.lessons || []) as Array<Record<string, string>>;
  const strengths = (art?.strengths || []) as string[];

  const overview = useMemo(() => {
    return art?.user_facing?.summary || art?.narrative?.summary || art?.overview?.text || null;
  }, [art]);

  async function askFollowUp() {
    const q = followUp.trim();
    if (!q || !selected) return;
    setAsking(true);
    setFollowAnswer(null);
    try {
      selectMoment(selected.moment_id);
      const tree = useGameTree.getState();
      const current = tree.nodes[tree.currentId];
      const req: CoachRequest = {
        question: q,
        position: current.position,
        player_id: playerId(),
        session_id: sessionId(),
        history: [],
        depth: "deep",
        explanation_id: explanationId || job?.explanation_id || undefined,
        workspace: {
          game_version: tree.gameVersion,
          current_node_id: current.id,
          current_ply: current.ply,
          path_length: current.position.moves.length,
        },
      };
      const res = await askCoach(req);
      setFollowAnswer(res.answer);
      useCoach.getState().registerVariations(res.lines);
      applyWorkspaceActions(res.workspace_actions || [], res.lines, useCoach.getState().knownVariations);
      if (res.lines?.[0]) {
        useLinePlayer.getState().open(res.lines[0], current.id);
      }
    } catch (e) {
      setFollowAnswer((e as Error).message);
    } finally {
      setAsking(false);
    }
  }

  return (
    <Stack gap="sm" p="sm" style={{ height: "100%", overflow: "auto" }}>
      <Group justify="space-between" align="flex-start">
        <div>
          <Text fw={600}>Game Explanations</Text>
          <Text size="xs" c="dimmed">
            Evidence-grounded lessons from shared Game Review — not a paraphrase of accuracy stats.
          </Text>
        </div>
        <Badge variant="light">{String(status)}</Badge>
      </Group>

      <Group gap="xs">
        <Select
          size="xs"
          w={140}
          label="Perspective"
          value={perspective}
          onChange={(v) => setPerspective((v as typeof perspective) || "observer")}
          data={[
            { value: "observer", label: "Observer" },
            { value: "white", label: "White" },
            { value: "black", label: "Black" },
          ]}
        />
        <Box style={{ flex: 1 }} />
        {busy ? (
          <Button size="xs" color="gray" leftSection={<IconX size={14} />} onClick={() => void cancel()}>
            Cancel
          </Button>
        ) : (
          <Tooltip label={reviewReady ? "Generate from current Game Review evidence" : "Run Game Review first"}>
            <Button
              size="xs"
              leftSection={<IconPlayerPlay size={14} />}
              disabled={!reviewReady}
              onClick={() => void start({ force: true })}
            >
              Explain game
            </Button>
          </Tooltip>
        )}
      </Group>

      {error && (
        <Text size="sm" c="red">
          {error}
        </Text>
      )}

      {overview && (
        <Box>
          <Text size="sm" fw={600}>
            Overview
          </Text>
          <Text size="sm" style={{ whiteSpace: "pre-wrap" }}>
            {overview}
          </Text>
        </Box>
      )}

      {moments.length > 0 && (
        <Box>
          <Text size="sm" fw={600}>
            Important moments
          </Text>
          <Stack gap={4} mt={4}>
            {moments.map((m) => (
              <Button
                key={m.moment_id}
                size="compact-xs"
                variant={selected?.moment_id === m.moment_id ? "filled" : "subtle"}
                justify="flex-start"
                onClick={() => selectMoment(m.moment_id)}
              >
                Ply {m.ply} · {m.san || "—"} · {m.classification_label || "moment"}
              </Button>
            ))}
          </Stack>
        </Box>
      )}

      {selected && (
        <Box>
          <Text size="sm" fw={600}>
            Explanation
          </Text>
          <Text size="xs" c="dimmed" mb={4}>
            {selected.investigation_question}
          </Text>
          <Text size="sm" style={{ whiteSpace: "pre-wrap" }}>
            {(selected.findings && selected.findings[0]?.text) ||
              (busy ? "Investigating…" : "No explanation text yet.")}
          </Text>
          {selected.findings?.[0]?.mechanism && (
            <Text size="sm" mt={6}>
              <Text span fw={600}>
                Mechanism:{" "}
              </Text>
              {selected.findings[0].mechanism}
            </Text>
          )}
          {selected.classification_discrepancy?.note && (
            <Text size="sm" c="orange" mt={6}>
              Classification note ({selected.classification_discrepancy.support}):{" "}
              {selected.classification_discrepancy.note}
            </Text>
          )}
          {selected.alternatives?.[0]?.pv_san && (
            <Group mt={8} gap="xs">
              <Text size="xs" c="dimmed">
                Review alternative: {selected.alternatives[0].san} ({selected.alternatives[0].pv_san.join(" ")})
              </Text>
            </Group>
          )}
        </Box>
      )}

      {lessons.length > 0 && (
        <Box>
          <Text size="sm" fw={600}>
            Lessons
          </Text>
          <Stack gap={6} mt={4}>
            {lessons.map((L, i) => (
              <Box key={i}>
                <Text size="sm" fw={500}>
                  {L.title}
                </Text>
                <Text size="xs">{L.what_to_notice}</Text>
                <Text size="xs" c="dimmed">
                  Habit: {L.habit} · When: {L.applies_when}
                </Text>
              </Box>
            ))}
          </Stack>
        </Box>
      )}

      {strengths.length > 0 && (
        <Box>
          <Text size="sm" fw={600}>
            Strengths
          </Text>
          <Text size="sm">{strengths.join(" · ")}</Text>
        </Box>
      )}

      <Box>
        <Text size="sm" fw={600}>
          Ask about this moment
        </Text>
        <Textarea
          size="xs"
          minRows={2}
          placeholder="Why was this move a mistake? Show me the alternative…"
          value={followUp}
          onChange={(e) => setFollowUp(e.currentTarget.value)}
          disabled={!selected || busy}
        />
        <Group justify="flex-end" mt={6}>
          <Button size="xs" loading={asking} disabled={!followUp.trim() || !selected} onClick={() => void askFollowUp()}>
            Ask coach
          </Button>
        </Group>
        {followAnswer && (
          <Text size="sm" mt={6} style={{ whiteSpace: "pre-wrap" }}>
            {followAnswer}
          </Text>
        )}
      </Box>

      {art?.diagnostics && (
        <Text size="xs" c="dimmed">
          {art.schema_version || "knightlife.game_explanations.v1"} · moments {art.diagnostics.moments_selected}/
          {art.diagnostics.moments_investigated} · llm {art.diagnostics.llm_calls ?? "?"} ·{" "}
          {art.diagnostics.elapsed_ms ?? "?"}ms
          {job?.reused ? " · reused" : ""}
        </Text>
      )}

      <Group gap="xs">
        <Button size="compact-xs" variant="subtle" onClick={() => useUi.getState().set({ workspaceMode: "review" })}>
          Open Game Review
        </Button>
        <Button size="compact-xs" variant="subtle" onClick={() => useUi.getState().set({ workspaceMode: "analysis" })}>
          Open Analysis
        </Button>
      </Group>
    </Stack>
  );
}
