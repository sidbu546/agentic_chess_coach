import { Box, Paper, Stack, Tooltip } from "@mantine/core";
import { IconChess, IconSettings } from "@tabler/icons-react";
import { useCallback, useRef } from "react";
import { Board } from "@/board/Board";
import { BoardControls } from "@/board/BoardControls";
import { LinePlayerBar } from "@/board/LinePlayerBar";
import { useBoardHotkeys } from "@/lib/useHotkeys";
import { NotationPanel } from "@/notation/NotationPanel";
import { CoachPanel } from "@/panels/CoachPanel";
import { EditPanel } from "@/panels/EditPanel";
import { EnginePanel } from "@/panels/EnginePanel";
import { ImportModal } from "@/panels/ImportModal";
import { useHealth } from "@/panels/InfoPanel";
import { SettingsModal } from "@/panels/SettingsModal";
import { LAYOUT_LIMITS, useLayout } from "@/state/layout";
import { useLinePlayer } from "@/state/linePlayer";
import { useUi } from "@/state/ui";

export default function App() {
  useBoardHotkeys();
  const editing = useUi((s) => s.editing);
  const playingLine = useLinePlayer((s) => s.line !== null);
  const rightPct = useLayout((s) => s.rightPct);
  const enginePct = useLayout((s) => s.enginePct);
  const notationPx = useLayout((s) => s.notationPx);
  const setLayout = useLayout((s) => s.set);

  const workspaceRef = useRef<HTMLElement>(null);
  const rightRef = useRef<HTMLElement>(null);

  const startColResize = useCallback(
    (e: React.PointerEvent) => {
      e.preventDefault();
      const root = workspaceRef.current;
      if (!root) return;
      const rect = root.getBoundingClientRect();
      const onMove = (ev: PointerEvent) => {
        const fromRight = ((rect.right - ev.clientX) / rect.width) * 100;
        setLayout({ rightPct: fromRight });
      };
      const onUp = () => {
        window.removeEventListener("pointermove", onMove);
        window.removeEventListener("pointerup", onUp);
      };
      window.addEventListener("pointermove", onMove);
      window.addEventListener("pointerup", onUp);
    },
    [setLayout],
  );

  const startEngineResize = useCallback(
    (e: React.PointerEvent) => {
      e.preventDefault();
      const root = rightRef.current;
      if (!root) return;
      const rect = root.getBoundingClientRect();
      const onMove = (ev: PointerEvent) => {
        const pct = ((ev.clientY - rect.top) / rect.height) * 100;
        setLayout({ enginePct: pct });
      };
      const onUp = () => {
        window.removeEventListener("pointermove", onMove);
        window.removeEventListener("pointerup", onUp);
      };
      window.addEventListener("pointermove", onMove);
      window.addEventListener("pointerup", onUp);
    },
    [setLayout],
  );

  const startNotationResize = useCallback(
    (e: React.PointerEvent) => {
      e.preventDefault();
      const startY = e.clientY;
      const startH = useLayout.getState().notationPx;
      const onMove = (ev: PointerEvent) => {
        setLayout({ notationPx: startH + (ev.clientY - startY) });
      };
      const onUp = () => {
        window.removeEventListener("pointermove", onMove);
        window.removeEventListener("pointerup", onUp);
      };
      window.addEventListener("pointermove", onMove);
      window.addEventListener("pointerup", onUp);
    },
    [setLayout],
  );

  return (
    <Box className="app-shell">
      <Rail />
      <main
        className="workspace"
        ref={workspaceRef}
        style={{ gridTemplateColumns: `minmax(0, 1fr) 6px minmax(${LAYOUT_LIMITS.rightPct.min}%, ${rightPct}%)` }}
      >
        <section className="board-pane" aria-label="Board">
          <Board />
          {editing ? (
            <Paper className="panel edit-panel-inline" withBorder>
              <EditPanel />
            </Paper>
          ) : (
            <>
              <Paper className="panel notation-panel" withBorder style={{ height: notationPx, flex: "none" }}>
                <NotationPanel embedded />
              </Paper>
              <div
                className="pane-resizer pane-resizer-h"
                role="separator"
                aria-orientation="horizontal"
                aria-label="Resize notation panel"
                onPointerDown={startNotationResize}
              />
              {playingLine ? <LinePlayerBar /> : <BoardControls />}
            </>
          )}
        </section>

        <div
          className="pane-resizer pane-resizer-v"
          role="separator"
          aria-orientation="vertical"
          aria-label="Resize analysis column"
          onPointerDown={startColResize}
        />

        <section className="side-pane" aria-label="Engine and coach" ref={rightRef}>
          <Paper className="panel engine-panel" withBorder style={{ flex: `0 0 ${enginePct}%` }}>
            <EnginePanel />
          </Paper>
          <div
            className="pane-resizer pane-resizer-h"
            role="separator"
            aria-orientation="horizontal"
            aria-label="Resize engine panel"
            onPointerDown={startEngineResize}
          />
          <Paper className="panel coach-shell" withBorder style={{ flex: "1 1 auto" }}>
            <CoachPanel />
          </Paper>
        </section>
      </main>
      <ImportModal />
      <SettingsModal />
    </Box>
  );
}

function Rail() {
  const health = useHealth();
  const status = health.loading ? "checking" : health.data ? (health.data.data.engine?.name === "mock" ? "mock" : "ok") : "offline";
  const label = { checking: "Checking chess API…", mock: "Chess API: mock server", ok: "Chess API connected", offline: "Chess API offline" }[status];
  return (
    <nav className="rail" aria-label="App">
      <Stack gap="md" align="center">
        <Tooltip label="KnightLife · Think64" position="right">
          <Box className="rail-logo" aria-label="KnightLife">
            <IconChess size={22} />
          </Box>
        </Tooltip>
      </Stack>
      <Stack gap="md" align="center">
        <Tooltip label={label} position="right">
          <Box className="status-dot" data-status={status} aria-label={label} />
        </Tooltip>
        <Tooltip label="Board settings" position="right">
          <Box component="button" type="button" className="rail-btn" aria-label="Board settings" onClick={() => useUi.getState().set({ settingsOpen: true })}>
            <IconSettings size={20} />
          </Box>
        </Tooltip>
      </Stack>
    </nav>
  );
}
