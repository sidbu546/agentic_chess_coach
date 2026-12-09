import {
  Alert,
  Button,
  FileButton,
  Group,
  Modal,
  Radio,
  Select,
  Stack,
  Tabs,
  Text,
  Textarea,
  TextInput,
} from "@mantine/core";
import { IconFileUpload, IconLink } from "@tabler/icons-react";
import { useMemo, useState } from "react";
import { importGameUrl } from "@/api/gameImport";
import { previewPgnGames, type PgnGamePreview } from "@/lib/pgnGames";
import { loadPgn } from "@/state/actions";
import { ROOT_ID, useGameTree } from "@/state/gameTree";
import { useReviewSession } from "@/state/reviewSession";

const SAMPLE = `[Event "Think64 sample"]
[White "Student"]
[Black "Opponent"]
[Result "1-0"]

1. e4 e5 2. Bc4 Nc6 3. Qh5 Nf6? 4. Qxf7# 1-0`;

export function GameReviewImportModal() {
  const opened = useReviewSession((s) => s.importOpen);
  const close = useReviewSession((s) => s.closeImport);
  const beginAnalysis = useReviewSession((s) => s.beginAnalysis);
  const perspective = useReviewSession((s) => s.perspective);
  const setSession = useReviewSession((s) => s.set);

  const nodes = useGameTree((s) => s.nodes);
  const headers = useGameTree((s) => s.headers);
  const hasCurrent = (nodes[ROOT_ID]?.children?.length ?? 0) > 0;

  const [tab, setTab] = useState<string | null>("pgn");
  const [pgn, setPgn] = useState("");
  const [url, setUrl] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);
  const [selectedGame, setSelectedGame] = useState<string | null>("0");

  const games = useMemo(() => previewPgnGames(pgn), [pgn]);
  const multi = games.length > 1;

  const applyPerspective = (p: string | null) => {
    if (p === "white" || p === "black" || p === "observer") setSession({ perspective: p });
  };

  const runImport = async (source: "pgn" | "url" | "current") => {
    setBusy(true);
    setError(null);
    try {
      if (source === "current") {
        if (!hasCurrent) throw new Error("No game is loaded on the board yet.");
      } else if (source === "url") {
        const result = await importGameUrl(url.trim());
        await loadPgn(result.pgn);
      } else {
        const chosen = multi ? games[Number(selectedGame || 0)] : games[0];
        if (!chosen?.text.trim()) throw new Error("Paste or upload a PGN first.");
        await loadPgn(chosen.text);
      }
      close();
      await beginAnalysis();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <Modal
      opened={opened}
      onClose={() => {
        if (!busy) close();
      }}
      title="Import a game for review"
      size="lg"
    >
      <Stack gap="sm">
        <Text size="sm" c="dimmed">
          Upload or paste a PGN, import a public Lichess / Chess.com link, or review the game already on the board.
        </Text>

        <Select
          label="Review perspective"
          description="Affects coaching emphasis only — not classifications or accuracy."
          value={perspective}
          onChange={applyPerspective}
          data={[
            { value: "observer", label: "Both / observer" },
            { value: "white", label: "White" },
            { value: "black", label: "Black" },
          ]}
        />

        <Tabs value={tab} onChange={(t) => (setTab(t), setError(null))}>
          <Tabs.List>
            <Tabs.Tab value="pgn">PGN</Tabs.Tab>
            <Tabs.Tab value="url" leftSection={<IconLink size={14} />}>
              Game URL
            </Tabs.Tab>
            <Tabs.Tab value="current" disabled={!hasCurrent}>
              Current game
            </Tabs.Tab>
          </Tabs.List>

          <Tabs.Panel value="pgn" pt="sm">
            <Stack gap="sm">
              <Textarea
                placeholder="Paste PGN notation…"
                autosize
                minRows={7}
                maxRows={14}
                value={pgn}
                onChange={(e) => {
                  setPgn(e.currentTarget.value);
                  setSelectedGame("0");
                }}
                styles={{ input: { fontFamily: "var(--mantine-font-family-monospace)", fontSize: 13 } }}
              />
              {multi && (
                <Radio.Group label="Multiple games found — choose one" value={selectedGame} onChange={setSelectedGame}>
                  <Stack gap={6} mt={6}>
                    {games.map((g) => (
                      <Radio key={g.index} value={String(g.index)} label={gameLabel(g)} />
                    ))}
                  </Stack>
                </Radio.Group>
              )}
              <Group justify="space-between">
                <Group gap="xs">
                  <FileButton
                    accept=".pgn,text/plain,application/x-chess-pgn"
                    onChange={async (f) => {
                      if (!f) return;
                      setPgn(await f.text());
                      setSelectedGame("0");
                    }}
                  >
                    {(props) => (
                      <Button {...props} variant="default" size="xs" leftSection={<IconFileUpload size={14} />}>
                        Upload .pgn
                      </Button>
                    )}
                  </FileButton>
                  <Button variant="subtle" size="xs" onClick={() => setPgn(SAMPLE)}>
                    Sample
                  </Button>
                </Group>
                <Button loading={busy} disabled={!pgn.trim()} onClick={() => void runImport("pgn")}>
                  Analyze game
                </Button>
              </Group>
            </Stack>
          </Tabs.Panel>

          <Tabs.Panel value="url" pt="sm">
            <Stack gap="sm">
              <TextInput
                placeholder="https://lichess.org/xxxxxxxx or https://www.chess.com/game/live/…"
                value={url}
                onChange={(e) => setUrl(e.currentTarget.value)}
              />
              <Text size="xs" c="dimmed">
                Public games only via documented Lichess export and Chess.com published archives. Private games will fail —
                paste the PGN instead.
              </Text>
              <Group justify="flex-end">
                <Button loading={busy} disabled={!url.trim()} onClick={() => void runImport("url")}>
                  Import & analyze
                </Button>
              </Group>
            </Stack>
          </Tabs.Panel>

          <Tabs.Panel value="current" pt="sm">
            <Stack gap="sm">
              <Text size="sm">
                {headers.White || "White"} vs {headers.Black || "Black"}
                {headers.Result && headers.Result !== "*" ? ` · ${headers.Result}` : ""}
              </Text>
              <Group justify="flex-end">
                <Button loading={busy} onClick={() => void runImport("current")}>
                  Review current game
                </Button>
              </Group>
            </Stack>
          </Tabs.Panel>
        </Tabs>

        {error && (
          <Alert color="red" variant="light" p="xs">
            <Text size="sm">{error}</Text>
          </Alert>
        )}

        <Group justify="flex-end">
          <Button variant="default" disabled={busy} onClick={close}>
            Cancel
          </Button>
        </Group>
      </Stack>
    </Modal>
  );
}

function gameLabel(g: PgnGamePreview): string {
  const players = [g.white, g.black].filter(Boolean).join(" vs ") || "Unnamed";
  const bits = [g.event, players, g.result, g.date].filter(Boolean);
  return `${g.index + 1}. ${bits.join(" · ")}`;
}
