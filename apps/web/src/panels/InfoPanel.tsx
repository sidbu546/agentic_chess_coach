import { ActionIcon, Badge, CopyButton, Group, ScrollArea, Stack, Table, Text, TextInput, Tooltip } from "@mantine/core";
import { IconCheck, IconCopy, IconRefresh } from "@tabler/icons-react";
import { useCallback, useEffect, useState } from "react";
import { CHESS_API_URL, chessApi, type WithSource } from "@/api/chessApi";
import type { HealthResponse } from "@schema";
import { COACH_API_URL } from "@/coach/coachApi";
import { useCurrentNode, useGameTree } from "@/state/gameTree";

type HealthState = {
  data: WithSource<HealthResponse> | undefined;
  error: unknown;
  loading: boolean;
};

/** Poll chess-api health so the rail recovers without a full page refresh. */
export function useHealth(nonce = 0): HealthState {
  const [state, setState] = useState<HealthState>({ data: undefined, error: undefined, loading: true });

  const refresh = useCallback(async () => {
    try {
      const data = await chessApi.health();
      setState({ data, error: undefined, loading: false });
    } catch (error) {
      setState({ data: undefined, error, loading: false });
    }
  }, []);

  useEffect(() => {
    let live = true;
    setState((s) => ({ ...s, loading: !s.data }));
    void (async () => {
      try {
        const data = await chessApi.health();
        if (live) setState({ data, error: undefined, loading: false });
      } catch (error) {
        if (live) setState({ data: undefined, error, loading: false });
      }
    })();
    const id = window.setInterval(() => {
      void refresh();
    }, 4000);
    const onFocus = () => {
      void refresh();
    };
    window.addEventListener("focus", onFocus);
    document.addEventListener("visibilitychange", onFocus);
    return () => {
      live = false;
      window.clearInterval(id);
      window.removeEventListener("focus", onFocus);
      document.removeEventListener("visibilitychange", onFocus);
    };
  }, [nonce, refresh]);

  return state;
}

export function InfoPanel() {
  const node = useCurrentNode();
  const headers = useGameTree((s) => s.headers);
  const [nonce, setNonce] = useState(0);
  const health = useHealth(nonce);
  const tags = Object.entries(headers).filter(([, v]) => v && v !== "?" && v !== "????.??.??");

  return (
    <ScrollArea className="tab-scroll" type="auto" offsetScrollbars>
      <Stack gap="md" p="xs">
        <Stack gap={4}>
          <Text fw={600} size="sm">
            Position
          </Text>
          <TextInput
            readOnly
            value={node.fen}
            size="xs"
            styles={{ input: { fontFamily: "var(--mantine-font-family-monospace)" } }}
            rightSection={
              <CopyButton value={node.fen}>
                {({ copied, copy }) => (
                  <ActionIcon variant="subtle" color={copied ? "teal" : "gray"} onClick={copy} aria-label="Copy FEN">
                    {copied ? <IconCheck size={14} /> : <IconCopy size={14} />}
                  </ActionIcon>
                )}
              </CopyButton>
            }
          />
          <Text size="xs" c="dimmed">
            Sent to the API as start FEN + {node.position.moves.length} move{node.position.moves.length === 1 ? "" : "s"}, so repetition
            can be detected.
          </Text>
        </Stack>

        {tags.length > 0 && (
          <Stack gap={4}>
            <Text fw={600} size="sm">
              Game
            </Text>
            <Table withRowBorders={false} verticalSpacing={2} fz="sm">
              <Table.Tbody>
                {tags.map(([k, v]) => (
                  <Table.Tr key={k}>
                    <Table.Td c="dimmed" w={110}>
                      {k}
                    </Table.Td>
                    <Table.Td>{v}</Table.Td>
                  </Table.Tr>
                ))}
              </Table.Tbody>
            </Table>
          </Stack>
        )}

        <Stack gap={4}>
          <Group justify="space-between">
            <Text fw={600} size="sm">
              Services
            </Text>
            <Tooltip label="Check again">
              <ActionIcon variant="subtle" color="gray" size="sm" onClick={() => setNonce((n) => n + 1)} aria-label="Re-check services">
                <IconRefresh size={14} />
              </ActionIcon>
            </Tooltip>
          </Group>
          <Group gap="xs">
            <Text size="sm" w={110} c="dimmed">
              Chess API
            </Text>
            {health.loading ? (
              <Badge variant="light" color="gray">
                checking
              </Badge>
            ) : health.data ? (
              <Badge variant="light" color={health.data.data.engine?.name === "mock" ? "orange" : "teal"}>
                {health.data.data.engine?.name === "mock" ? "mock" : health.data.data.status} · schema {health.data.data.schema_version}
              </Badge>
            ) : (
              <Badge variant="light" color="red">
                offline
              </Badge>
            )}
          </Group>
          <Text size="xs" c="dimmed" ff="monospace">
            {CHESS_API_URL}
          </Text>
          <Group gap="xs" mt={4}>
            <Text size="sm" w={110} c="dimmed">
              Coach
            </Text>
            <Text size="xs" c="dimmed" ff="monospace">
              {COACH_API_URL}
            </Text>
          </Group>
        </Stack>
      </Stack>
    </ScrollArea>
  );
}
