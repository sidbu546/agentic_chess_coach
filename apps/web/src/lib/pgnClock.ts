import type { TreeNode } from "@/state/gameTree";

const CLOCK_TAG = /\[%clk\s+(?:(\d+):)?(\d{1,2}):(\d{2})(?:\.\d+)?\s*\]/i;

export function readPgnClock(comment: string | null): number | undefined {
  const match = comment?.match(CLOCK_TAG);
  if (!match) return undefined;
  const [, hours, minutes, seconds] = match;
  const total = Number(hours ?? 0) * 3600 + Number(minutes) * 60 + Number(seconds);
  if (Number(seconds) < 60 && (!hours || Number(minutes) < 60) && Number.isSafeInteger(total)) {
    return total;
  }
}

export function withoutPgnClock(comment: string | null | undefined): string {
  return comment?.replace(new RegExp(CLOCK_TAG.source, "gi"), "").trim() ?? "";
}

export function startingPgnClock(timeControl: string | undefined, nodes: Record<string, TreeNode>): number | undefined {
  // Only simple real-time controls define the same initial clock for both sides.
  const match = timeControl?.trim().match(/^(\d+)(?:\+\d+)?$/);
  if (!match || !Object.values(nodes).some((node) => readPgnClock(node.comment) !== undefined)) return undefined;
  const seconds = Number(match[1]);
  return Number.isSafeInteger(seconds) && seconds > 0 ? seconds : undefined;
}

export function clocksAtNode(node: TreeNode, nodes: Record<string, TreeNode>, initial?: number) {
  const clocks: { white?: number; black?: number } = {};
  for (let current: TreeNode | undefined = node; current?.move; current = nodes[current.parentId ?? ""]) {
    // A [%clk] is the mover's remaining time. The post-move FEN belongs to the other side.
    const mover = current.fen.split(" ", 2)[1] === "b" ? "white" : "black";
    clocks[mover] ??= readPgnClock(current.comment);
    if (clocks.white !== undefined && clocks.black !== undefined) break;
  }
  return { white: clocks.white ?? initial, black: clocks.black ?? initial };
}

export function formatPgnClock(seconds?: number): string {
  if (seconds === undefined) return "--:--";
  const hours = Math.floor(seconds / 3600);
  const minutes = Math.floor(seconds / 60) % 60;
  const remainder = String(seconds % 60).padStart(2, "0");
  return hours ? `${hours}:${String(minutes).padStart(2, "0")}:${remainder}` : `${minutes}:${remainder}`;
}
