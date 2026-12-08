/**
 * Phase 9: execute typed coach workspace actions against the existing game tree.
 * Non-destructive: navigation never deletes moves; variations open in the line player.
 */
import type { CoachLine, WorkspaceAction } from "@/coach/types";
import { pathTo, ROOT_ID, useGameTree, type TreeNode } from "./gameTree";
import { useLinePlayer } from "./linePlayer";

export interface WorkspaceActionResult {
  ok: boolean;
  action: WorkspaceAction;
  message: string;
}

function nodeAtPlyOnPath(nodes: Record<string, TreeNode>, currentId: string, ply: number): string | null {
  const path = pathTo(nodes, currentId);
  if (ply <= 0) return ROOT_ID;
  const hit = path.find((n) => n.ply === ply);
  if (hit) return hit.id;
  // Target is ahead of the current node: walk mainline children from current.
  if (ply > (path.at(-1)?.ply ?? 0)) {
    let id = currentId;
    while (nodes[id] && nodes[id].ply < ply) {
      const child = nodes[id].children[0];
      if (!child) break;
      id = child;
    }
    return nodes[id]?.ply === ply ? id : null;
  }
  // Behind current but not on path (shouldn't happen) — walk from root mainline.
  let id = ROOT_ID;
  while (nodes[id] && nodes[id].ply < ply) {
    const child = nodes[id].children[0];
    if (!child) break;
    id = child;
  }
  return nodes[id]?.ply === ply ? id : null;
}

function findStartNodeForLine(line: CoachLine): string {
  const { nodes, currentId } = useGameTree.getState();
  const path = pathTo(nodes, currentId);
  for (let i = path.length - 1; i >= 0; i--) {
    if (path[i].fen === line.start_fen) return path[i].id;
  }
  for (const n of Object.values(nodes)) {
    if (n.fen === line.start_fen) return n.id;
  }
  return currentId;
}

export function applyWorkspaceActions(
  actions: WorkspaceAction[] | undefined,
  lines: CoachLine[] | undefined,
): WorkspaceActionResult[] {
  if (!actions?.length) return [];
  const tree = useGameTree.getState();
  const results: WorkspaceActionResult[] = [];

  for (const action of actions) {
    if (
      action.expected_game_version != null &&
      action.expected_game_version !== tree.gameVersion
    ) {
      results.push({
        ok: false,
        action,
        message: "Stale workspace action — the game changed since the question was asked.",
      });
      continue;
    }

    try {
      switch (action.type) {
        case "go_start": {
          useLinePlayer.getState().close();
          tree.start();
          results.push({ ok: true, action, message: action.label ?? "Moved to the starting position." });
          break;
        }
        case "go_end": {
          useLinePlayer.getState().close();
          tree.end();
          results.push({ ok: true, action, message: action.label ?? "Moved to the end of the line." });
          break;
        }
        case "go_relative": {
          useLinePlayer.getState().close();
          const delta = action.delta ?? 0;
          if (delta === 0) {
            results.push({ ok: false, action, message: "No move delta given." });
            break;
          }
          const step = delta > 0 ? tree.next : tree.prev;
          for (let i = 0; i < Math.abs(delta); i++) step();
          results.push({
            ok: true,
            action,
            message: action.label ?? `Moved ${delta > 0 ? "forward" : "back"} ${Math.abs(delta)}.`,
          });
          break;
        }
        case "go_ply":
        case "go_move": {
          useLinePlayer.getState().close();
          const ply = action.ply ?? 0;
          const id = nodeAtPlyOnPath(tree.nodes, tree.currentId, ply);
          if (!id) {
            results.push({
              ok: false,
              action,
              message: `Could not find ${action.label ?? `ply ${ply}`} on the current line.`,
            });
            break;
          }
          tree.goTo(id);
          results.push({ ok: true, action, message: action.label ?? `Moved to ply ${ply}.` });
          break;
        }
        case "show_line": {
          const idx = action.line_index ?? 0;
          const line = lines?.[idx];
          if (!line?.steps?.length) {
            results.push({ ok: false, action, message: "No verified variation available to show." });
            break;
          }
          const startId = findStartNodeForLine(line);
          tree.goTo(startId);
          useLinePlayer.getState().open(line, startId);
          results.push({
            ok: true,
            action,
            message: action.label ?? `Showing variation: ${line.title || "line"}`,
          });
          break;
        }
        case "close_line": {
          const lp = useLinePlayer.getState();
          if (lp.startNodeId && tree.nodes[lp.startNodeId]) tree.goTo(lp.startNodeId);
          lp.close();
          results.push({ ok: true, action, message: action.label ?? "Returned to the game." });
          break;
        }
        default:
          results.push({ ok: false, action, message: `Unknown action type: ${(action as WorkspaceAction).type}` });
      }
    } catch (err) {
      results.push({ ok: false, action, message: (err as Error).message || "Workspace action failed." });
    }
  }
  return results;
}
