import { ActionIcon, Alert, Badge, Box, Button, Collapse, Group, Loader, Menu, ScrollArea, Stack, Switch, Text, Textarea, Tooltip, UnstyledButton } from "@mantine/core";
import {
  IconChevronDown,
  IconChevronRight,
  IconCircleCheck,
  IconCircleX,
  IconEye,
  IconEyeOff,
  IconHelpCircle,
  IconHistory,
  IconPlayerPlayFilled,
  IconSend,
  IconTrash,
  IconUser,
} from "@tabler/icons-react";
import { useEffect, useRef, useState } from "react";
import { positionKey } from "@/api/chessApi";
import { askCoach, CoachApiError, COACH_API_URL } from "@/coach/coachApi";
import { useConversationHistory } from "@/coach/conversationHistory";
import { playerId, sessionId, useCoach, type ChatMessage } from "@/coach/coachStore";
import { usePlayer } from "@/coach/playerStore";
import type { CheckedClaim, CoachLine } from "@/coach/types";
import { SafeMarkdown } from "@/lib/safeMarkdown";
import { navigateReviewMomentFromQuestion, nodeSnapshot, workspaceDidNavigate } from "@/review/navigate";
import { useGameAnalysis } from "@/state/gameAnalysis";
import { useGameExplanations } from "@/state/gameExplanations";
import { moveNumber, pathTo, ROOT_ID, useCurrentNode, useGameTree } from "@/state/gameTree";
import { lineText, useLinePlayer } from "@/state/linePlayer";
import { useReviewSession } from "@/state/reviewSession";
import { useSettings } from "@/state/settings";
import { useUi } from "@/state/ui";
import { applyWorkspaceActions } from "@/state/workspaceActions";
import { PlayerModal } from "./PlayerModal";

const SUGGESTIONS = [
  "What's the best move here, and why?",
  "Go back to the first move",
  "What other variations are possible?",
  "Show that variation on the board",
];

const REVIEW_SUGGESTIONS = [
  "Where did Black blunder?",
  "What were the key mistakes?",
  "What should I have played instead?",
  "What should I practice after this game?",
];

let msgCounter = 0;
const newMsgId = () => `msg${++msgCounter}`;

export function CoachPanel({ reviewMode = false }: { reviewMode?: boolean }) {
  const node = useCurrentNode();
  const nodes = useGameTree((s) => s.nodes);
  const rootFen = nodes[ROOT_ID].fen;
  const { messages, shownId, add, update, show, clear, registerVariations, rememberShownVariation } = useCoach();
  const conversations = useConversationHistory((s) => s.conversations);
  const activeId = useConversationHistory((s) => s.activeId);
  const saveActive = useConversationHistory((s) => s.saveActive);
  const startFresh = useConversationHistory((s) => s.startFresh);
  const loadConversation = useConversationHistory((s) => s.loadConversation);
  const removeConversation = useConversationHistory((s) => s.removeConversation);
  const [draft, setDraft] = useState("");
  const [thinkHarder, setThinkHarder] = useState(false);
  const [profileOpen, setProfileOpen] = useState(false);
  const profile = usePlayer((s) => s.profile);
  const loadProfile = usePlayer((s) => s.load);
  const viewport = useRef<HTMLDivElement>(null);
  const busy = messages.some((m) => m.status === "pending");
  const historyItems = conversations.filter((c) => c.messages.some((m) => m.status === "ok"));

  useEffect(() => {
    loadProfile();
  }, [loadProfile]);

  useEffect(() => {
    viewport.current?.scrollTo({ top: viewport.current.scrollHeight, behavior: "smooth" });
  }, [messages.length, messages.at(-1)?.status]);

  // Keep the active conversation synced with board + messages (skip in-flight coach replies).
  useEffect(() => {
    if (busy) return;
    if (!messages.some((m) => m.status === "ok")) return;
    saveActive();
  }, [messages, busy, saveActive, nodes, node.id]);

  const where = (nodeId: string) => {
    const n = nodes[nodeId];
    if (!n?.move) return "start position";
    const mn = moveNumber(rootFen, n.ply);
    return `after ${mn.number}${mn.white ? "." : "..."} ${n.move.san}`;
  };

  const send = async (question: string) => {
    const q = question.trim();
    if (!q || busy) return;
    setDraft("");
    const tree = useGameTree.getState();
    const key = positionKey(node.position);
    const history = messages
      .filter((m) => m.status === "ok")
      .slice(-6)
      .map((m) => ({ role: m.role, content: m.text, fen: m.fen }));
    add({ id: newMsgId(), role: "user", text: q, positionKey: key, nodeId: node.id, fen: node.fen, status: "ok" });
    const id = newMsgId();
    add({ id, role: "coach", text: "", positionKey: key, nodeId: node.id, fen: node.fen, status: "pending" });
    try {
      const res = await askCoach({
        question: q,
        position: node.position,
        last_move: node.move,
        player_id: playerId(),
        history,
        depth: thinkHarder ? "deep" : "auto",
        session_id: sessionId(),
        // The side at the bottom of the board is the player's side.
        player_color: useSettings.getState().orientation,
        workspace: {
          game_version: tree.gameVersion,
          current_node_id: node.id,
          current_ply: node.ply,
          path_length: Math.max(0, pathTo(tree.nodes, node.id).length - 1),
        },
        explanation_id: useGameExplanations.getState().explanationId,
        ...(reviewMode
          ? {
              review_session_id: useReviewSession.getState().sessionId,
              review_perspective: useReviewSession.getState().perspective,
              review_stage: "interactive" as const,
            }
          : {}),
      });
      registerVariations(res.lines);
      const known = useCoach.getState().knownVariations;
      const applied = applyWorkspaceActions(res.workspace_actions, res.lines ?? [], known);
      for (const r of applied) {
        if (r.ok && r.action.type === "show_line" && (r.action.variation_id || r.action.line?.variation_id)) {
          rememberShownVariation(r.action.variation_id || r.action.line?.variation_id || null);
        }
      }
      // Game Review: locating blunders / key moments should jump the board to the first match.
      let jumped = workspaceDidNavigate(applied) ? useGameTree.getState().nodes[useGameTree.getState().currentId] : null;
      if (reviewMode && !jumped) {
        jumped =
          navigateReviewMomentFromQuestion(q, {
            playerColor: useSettings.getState().orientation,
          }) ?? null;
      }
      const at = jumped ? nodeSnapshot(jumped) : null;
      update(id, {
        status: "ok",
        text: res.answer,
        annotations: res.annotations,
        claims: res.claims,
        lines: res.lines ?? [],
        toolsUsed: res.tools_used,
        model: res.model,
        tier: res.tier,
        usage: res.usage,
        workspaceFeedback: applied.map((r) => ({ ok: r.ok, message: r.message })),
        ...(at ? { nodeId: at.nodeId, fen: at.fen, positionKey: at.positionKey } : {}),
      });
      if (res.annotations.arrows.length || res.annotations.highlights.length) show(id);
      loadProfile(); // the answer may have added a mistake or a session
    } catch (err) {
      const offline = err instanceof CoachApiError && err.offline;
      update(id, {
        status: "error",
        text: offline
          ? `The coach service isn't running at ${COACH_API_URL}. Start services/coach, then ask again.`
          : (err as Error).message,
      });
    }
  };

  return (
    <Box className="coach-panel">
      <ScrollArea className="chat-scroll" viewportRef={viewport} type="auto" offsetScrollbars>
        <Stack gap="sm" p="xs">
          {messages.length === 0 && (
            <Stack gap="xs" mt="md">
              <Text fw={600}>{reviewMode ? "Ask about this reviewed game" : "Ask your coach about this position"}</Text>
              <Text size="sm" c="dimmed">
                {reviewMode
                  ? "Navigate any move, explore alternatives, and ask why decisions mattered. Stockfish above stays live."
                  : "Get grounded coaching on plans, tactics, and openings. Ask to move the board or replay a variation you discussed."}
              </Text>
              <Group gap={6} mt={4}>
                {(reviewMode ? REVIEW_SUGGESTIONS : SUGGESTIONS).map((s) => (
                  <Button key={s} size="compact-sm" variant="light" radius="xl" onClick={() => send(s)}>
                    {s}
                  </Button>
                ))}
              </Group>
            </Stack>
          )}
          {messages.map((m) => (
            <Message
              key={m.id}
              m={m}
              where={where(m.nodeId)}
              here={m.positionKey === positionKey(node.position)}
              shown={shownId === m.id}
              onToggleShow={() => show(shownId === m.id ? null : m.id)}
              onJump={() => {
                if (nodes[m.nodeId]) useGameTree.getState().goTo(m.nodeId);
                if (m.annotations) show(m.id);
              }}
              onPlay={(line) => {
                if (!nodes[m.nodeId]) return;
                useGameTree.getState().goTo(m.nodeId);
                show(null);
                useLinePlayer.getState().open(line, m.nodeId);
              }}
            />
          ))}
        </Stack>
      </ScrollArea>

      <Box className="chat-input">
        <Group justify="space-between" mb={6}>
          <Tooltip label="Use the stronger reasoning tier for this question (slower, costs more)" multiline maw={260}>
            <Switch
              size="xs"
              label="Think harder"
              checked={thinkHarder}
              onChange={(e) => setThinkHarder(e.currentTarget.checked)}
            />
          </Tooltip>
          <Group gap={6}>
            {draft.length > 3500 && (
              <Text size="xs" c={draft.length >= 4000 ? "red" : "dimmed"}>
                {draft.length}/4000
              </Text>
            )}
            <Tooltip label="Your level and how much detail the coach gives. Click to change.">
              <Button
                size="compact-xs"
                variant="light"
                color="gray"
                leftSection={<IconUser size={12} />}
                onClick={() => setProfileOpen(true)}
              >
                {profile ? `${cap(profile.level)} · ${profile.explanation_depth}` : "Profile"}
              </Button>
            </Tooltip>
            <Menu shadow="md" width={320} position="top-end" withinPortal>
              <Menu.Target>
                <Tooltip label="Previous conversations (each keeps its board notation)">
                  <ActionIcon
                    variant="transparent"
                    color="gray"
                    size="md"
                    aria-label="Conversation history"
                    className="conversation-history-btn"
                  >
                    <IconHistory size={20} stroke={1.5} color="var(--mantine-color-gray-2)" />
                  </ActionIcon>
                </Tooltip>
              </Menu.Target>
              <Menu.Dropdown>
                <Menu.Label>Conversations</Menu.Label>
                {historyItems.length === 0 && (
                  <Menu.Item disabled>No saved conversations yet</Menu.Item>
                )}
                {historyItems.map((c) => (
                  <Menu.Item
                    key={c.id}
                    onClick={() => {
                      useLinePlayer.getState().close();
                      useGameAnalysis.getState().clear();
                      useUi.getState().set({ hoverShapes: [] });
                      loadConversation(c.id);
                    }}
                    rightSection={
                      activeId === c.id ? (
                        <Badge size="xs" variant="light">
                          open
                        </Badge>
                      ) : (
                        <ActionIcon
                          size="xs"
                          variant="subtle"
                          color="gray"
                          aria-label="Delete conversation"
                          onClick={(e) => {
                            e.stopPropagation();
                            removeConversation(c.id);
                            if (activeId === c.id) clear();
                          }}
                        >
                          <IconTrash size={12} />
                        </ActionIcon>
                      )
                    }
                  >
                    <Stack gap={0} maw={220}>
                      <Text size="xs" fw={600} truncate>
                        {c.title}
                      </Text>
                      <Text size="xs" c="dimmed" truncate>
                        {c.moveCount} moves · {new Date(c.updatedAt).toLocaleString()}
                      </Text>
                    </Stack>
                  </Menu.Item>
                ))}
                <Menu.Divider />
                <Menu.Item
                  onClick={() => {
                    startFresh();
                  }}
                >
                  New conversation (same board)
                </Menu.Item>
              </Menu.Dropdown>
            </Menu>
          </Group>
        </Group>
        <Textarea
          className="coach-input"
          placeholder="Ask about the position…"
          description="Enter to send · Shift+Enter for a new line"
          autosize
          minRows={2}
          maxRows={6}
          maxLength={4000}
          value={draft}
          onChange={(e) => setDraft(e.currentTarget.value)}
          onKeyDown={(e) => {
            if (e.key === "Enter" && !e.shiftKey) {
              e.preventDefault();
              send(draft);
            }
          }}
          rightSectionWidth={72}
          rightSection={
            <Group gap={2} wrap="nowrap">
              {messages.length > 0 && (
                <Tooltip label="Clear conversation (kept in history)">
                  <ActionIcon
                    variant="subtle"
                    color="gray"
                    onClick={() => startFresh()}
                    aria-label="Clear conversation"
                  >
                    <IconTrash size={16} />
                  </ActionIcon>
                </Tooltip>
              )}
              <ActionIcon variant="filled" onClick={() => send(draft)} disabled={!draft.trim() || busy} aria-label="Send">
                <IconSend size={16} />
              </ActionIcon>
            </Group>
          }
        />
      </Box>
      <PlayerModal opened={profileOpen} onClose={() => setProfileOpen(false)} />
    </Box>
  );
}

const cap = (s: string) => s.charAt(0).toUpperCase() + s.slice(1);

function Message({
  m,
  where,
  here,
  shown,
  onToggleShow,
  onJump,
  onPlay,
}: {
  m: ChatMessage;
  where: string;
  here: boolean;
  shown: boolean;
  onToggleShow: () => void;
  onJump: () => void;
  onPlay: (line: CoachLine) => void;
}) {
  if (m.role === "user") {
    return (
      <Box className="msg msg-user">
        <Text size="sm">{m.text}</Text>
        <Text size="xs" c="dimmed" mt={2} className="msg-where" onClick={onJump}>
          {where}
        </Text>
      </Box>
    );
  }
  if (m.status === "pending") {
    return (
      <Group className="msg msg-coach" gap="xs">
        <Loader size="xs" type="dots" />
        <Text size="sm" c="dimmed">
          Analysing and checking claims…
        </Text>
      </Group>
    );
  }
  if (m.status === "error") {
    return (
      <Alert color="red" variant="light" p="xs">
        <Text size="sm">{m.text}</Text>
      </Alert>
    );
  }
  const hasShapes = !!m.annotations && (m.annotations.arrows.length > 0 || m.annotations.highlights.length > 0);
  const [techOpen, setTechOpen] = useState(false);
  return (
    <Box className="msg msg-coach">
      <SafeMarkdown text={m.text} />
      {m.workspaceFeedback && m.workspaceFeedback.length > 0 && (
        <Stack gap={4} mt={6}>
          {m.workspaceFeedback.map((f, i) => (
            <Text key={i} size="xs" c={f.ok ? "teal" : "orange"} className="workspace-feedback">
              {f.ok ? "Board: " : "Board action failed: "}
              {f.message}
            </Text>
          ))}
        </Stack>
      )}
      {m.lines && m.lines.length > 0 && <Lines lines={m.lines} onPlay={onPlay} />}
      {m.claims && m.claims.length > 0 && <Claims claims={m.claims} />}
      <Group gap={6} mt={6} justify="space-between">
        <UnstyledButton className="tech-toggle" onClick={() => setTechOpen((o) => !o)} aria-expanded={techOpen}>
          <Group gap={4}>
            {techOpen ? <IconChevronDown size={12} /> : <IconChevronRight size={12} />}
            <Text size="xs" c="dimmed">
              Technical details
            </Text>
          </Group>
        </UnstyledButton>
        {hasShapes && (
          <Tooltip label={here ? (shown ? "Hide coach arrows" : "Show coach arrows") : `Go to the position (${where})`}>
            <ActionIcon size="sm" variant={shown && here ? "light" : "subtle"} onClick={here ? onToggleShow : onJump} aria-label="Toggle arrows">
              {shown && here ? <IconEye size={14} /> : <IconEyeOff size={14} />}
            </ActionIcon>
          </Tooltip>
        )}
      </Group>
      <Collapse expanded={techOpen}>
        <Group gap={4} mt={6} className="tech-details">
          {m.tier && (
            <Badge size="xs" variant="light" color={m.tier === "deep" ? "violet" : m.tier === "fallback" ? "orange" : "blue"}>
              {m.tier} · {m.model}
            </Badge>
          )}
          {m.usage && (
            <Text size="xs" c="dimmed">
              {m.usage.llm_calls} call(s) · {m.usage.input_tokens.toLocaleString()} in · {m.usage.output_tokens.toLocaleString()} out
            </Text>
          )}
          {m.toolsUsed?.map((t) => (
            <Badge key={t} size="xs" variant="outline" color="gray">
              {t}
            </Badge>
          ))}
        </Group>
      </Collapse>
    </Box>
  );
}

function Lines({ lines, onPlay }: { lines: CoachLine[]; onPlay: (line: CoachLine) => void }) {
  const playing = useLinePlayer((s) => s.line);
  return (
    <Stack gap={4} mt={8}>
      {lines.map((line, i) => {
        const last = line.steps[line.steps.length - 1];
        return (
          <Group key={i} className="line-chip" gap={8} wrap="nowrap" justify="space-between">
            <Text size="xs" style={{ fontVariantNumeric: "tabular-nums" }} lineClamp={2}>
              {lineText(line)}
            </Text>
            <Group gap={6} wrap="nowrap" style={{ flexShrink: 0 }}>
              {last.state === "checkmate" && (
                <Badge size="xs" color="red" variant="light">
                  mate
                </Badge>
              )}
              <Button
                size="compact-xs"
                variant={playing === line ? "filled" : "light"}
                leftSection={<IconPlayerPlayFilled size={11} />}
                onClick={() => onPlay(line)}
              >
                Play
              </Button>
            </Group>
          </Group>
        );
      })}
    </Stack>
  );
}

function Claims({ claims }: { claims: CheckedClaim[] }) {
  return (
    <Stack gap={2} mt={8} className="claims">
      {claims.map((c, i) => {
        const v = c.result.verdict;
        const Icon = v === "supported" ? IconCircleCheck : v === "refuted" ? IconCircleX : IconHelpCircle;
        const color = v === "supported" ? "teal" : v === "refuted" ? "red" : "gray";
        return (
          <Tooltip
            key={i}
            label={c.checked ? `Coach wrote: “${c.text}” · Verifier: ${c.result.reason}` : c.result.reason}
            multiline
            maw={340}
            openDelay={300}
          >
            <Group gap={6} wrap="nowrap" align="flex-start">
              <Icon size={14} color={`var(--mantine-color-${color}-5)`} style={{ flexShrink: 0, marginTop: 2 }} />
              {/* Show what was actually checked, so a tick never claims more than the verifier tested. */}
              <Text size="xs" c={v === "supported" ? undefined : "dimmed"} td={v === "refuted" ? "line-through" : undefined}>
                {c.checked || c.text}
              </Text>
            </Group>
          </Tooltip>
        );
      })}
    </Stack>
  );
}
