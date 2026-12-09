/**
 * Phase 9 / 9.0: execute typed coach workspace actions against the existing game tree.
 * Non-destructive: navigation never deletes moves; variations open in the line player.
 *
 * game_version = game revision (import/reset). Selected-node changes do not bump it.
 * Relative/absolute ply targets are resolved from request-time from_node_id / target_ply.
 */
import type { CoachLine, WorkspaceAction } from "@/coach/types";
import { pathTo, ROOT_ID, useGameTree, type TreeNode } from "./gameTree";
import { useLinePlayer } from "./linePlayer";

export interface WorkspaceActionResult {
  ok: boolean;
  action: WorkspaceAction;
  message: string;
}

function nodeAtPlyOnPath(nodes: Record<string, TreeNode>, baseId: string, ply: number): string | null {
  const base = nodes[baseId] ? baseId : ROOT_ID;
  const path = pathTo(nodes, base);
  if (ply <= 0) return ROOT_ID;
  const hit = path.find((n) => n.ply === ply);
  if (hit) return hit.id;
  // Target is ahead of the base node: walk mainline children from base.
  if (ply > (path.at(-1)?.ply ?? 0)) {
    let id = base;
    while (nodes[id] && nodes[id].ply < ply) {
      const child = nodes[id].children[0];
      if (!child) break;
      id = child;
    }
    return nodes[id]?.ply === ply ? id : null;
  }
  // Behind base but not on path — walk from root mainline.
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

function lineFromAction(action: WorkspaceAction, lines: CoachLine[] | undefined, known: CoachLine[]): CoachLine | null {
  if (action.line?.steps?.length) {
    return {
      title: action.line.title || action.line.label || "",
      start_fen: action.line.start_fen,
      steps: action.line.steps,
      variation_id: action.line.variation_id ?? action.variation_id ?? undefined,
      label: action.line.label,
      provenance: action.line.provenance,
    };
  }
  if (action.variation_id) {
    const rootFen = useGameTree.getState().nodes[ROOT_ID]?.fen;
    const sameGame = (l: CoachLine) => !rootFen || !l.start_fen || l.start_fen === rootFen;
    const hit =
      known.find((l) => l.variation_id === action.variation_id && sameGame(l)) ??
      lines?.find((l) => l.variation_id === action.variation_id && sameGame(l));
    if (hit?.steps?.length) return hit;
  }
  const idx = action.line_index ?? 0;
  const line = lines?.[idx];
  return line?.steps?.length ? line : null;
}

export function applyWorkspaceActions(
  actions: WorkspaceAction[] | undefined,
  lines: CoachLine[] | undefined,
  knownVariations: CoachLine[] = [],
): WorkspaceActionResult[] {
  if (!actions?.length) return [];
  const tree = useGameTree.getState();
  const results: WorkspaceActionResult[] = [];

  for (const action of actions) {
    if (action.expected_game_version != null && action.expected_game_version !== tree.gameVersion) {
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
          // Prefer end of the line that contained the request node, not a different branch the user clicked meanwhile.
          const fromId = action.from_node_id && tree.nodes[action.from_node_id] ? action.from_node_id : tree.currentId;
          tree.goTo(fromId);
          tree.end();
          results.push({ ok: true, action, message: action.label ?? "Moved to the end of the line." });
          break;
        }
        case "go_relative":
        case "go_ply":
        case "go_move": {
          useLinePlayer.getState().close();
          const fromId =
            action.target_node_id && tree.nodes[action.target_node_id]
              ? null
              : action.from_node_id && tree.nodes[action.from_node_id]
                ? action.from_node_id
                : tree.currentId;

          if (action.target_node_id && tree.nodes[action.target_node_id]) {
            tree.goTo(action.target_node_id);
            results.push({ ok: true, action, message: action.label ?? `Moved to ${action.target_node_id}.` });
            break;
          }

          const targetPly =
            action.target_ply != null
              ? action.target_ply
              : action.ply != null
                ? action.ply
                : action.type === "go_relative"
                  ? Math.max(0, (tree.nodes[fromId!]?.ply ?? 0) + (action.delta ?? 0))
                  : null;

          if (targetPly == null) {
            results.push({ ok: false, action, message: "No target ply given." });
            break;
          }

          const baseId = fromId ?? tree.currentId;
          const id = nodeAtPlyOnPath(tree.nodes, baseId, targetPly);
          if (!id) {
            results.push({
              ok: false,
              action,
              message: `Could not find ${action.label ?? `ply ${targetPly}`} on the line from the question position.`,
            });
            break;
          }
          tree.goTo(id);
          results.push({ ok: true, action, message: action.label ?? `Moved to ply ${targetPly}.` });
          break;
        }
        case "show_line": {
          const line = lineFromAction(action, lines, knownVariations);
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
            message: action.label ?? `Showing variation: ${line.title || line.label || "line"}`,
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
