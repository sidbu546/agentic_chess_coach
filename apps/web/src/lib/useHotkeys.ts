import { useEffect } from "react";
import { useGameTree } from "@/state/gameTree";
import { useLinePlayer } from "@/state/linePlayer";
import { useSettings } from "@/state/settings";
import { useUi } from "@/state/ui";

/**
 * Board shortcuts: ← / → step moves only.
 * ↑ / ↓ are ignored (no start/end) so they don't fight focused controls or scroll.
 * Home / End still jump to the ends. Ignored while typing.
 */
export function useBoardHotkeys() {
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const t = e.target as HTMLElement | null;
      if (t && (t.isContentEditable || ["INPUT", "TEXTAREA", "SELECT"].includes(t.tagName))) return;
      if (e.metaKey || e.ctrlKey || e.altKey) return;
      if (useUi.getState().editing) return;

      // Swallow vertical arrows so they don't scroll / move button focus.
      if (e.key === "ArrowUp" || e.key === "ArrowDown") {
        e.preventDefault();
        e.stopPropagation();
        return;
      }

      const player = useLinePlayer.getState();
      if (player.line) {
        // While a coach line plays back, left/right step the line.
        const n = player.line.steps.length;
        const lineActions: Record<string, () => void> = {
          ArrowLeft: () => player.step(-1),
          ArrowRight: () => player.step(1),
          Home: () => player.go(0),
          End: () => player.go(n),
          " ": () => player.setPlaying(!player.playing),
          Escape: player.close,
        };
        const act = lineActions[e.key];
        if (act) {
          e.preventDefault();
          e.stopPropagation();
          act();
        }
        return;
      }

      const tree = useGameTree.getState();
      const actions: Record<string, () => void> = {
        ArrowLeft: tree.prev,
        ArrowRight: tree.next,
        Home: tree.start,
        End: tree.end,
        f: () => {
          const s = useSettings.getState();
          s.set({ orientation: s.orientation === "white" ? "black" : "white" });
        },
      };
      const action = actions[e.key];
      if (action) {
        e.preventDefault();
        e.stopPropagation();
        action();
      }
    };
    // Capture so left/right always navigate the game, even when a move/PV button is focused.
    window.addEventListener("keydown", onKey, true);
    return () => window.removeEventListener("keydown", onKey, true);
  }, []);
}
