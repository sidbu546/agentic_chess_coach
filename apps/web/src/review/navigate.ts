/**
 * Game Review board navigation helpers.
 * Review-report ply indexes the parent before the played move; the tree node
 * after that move is at gameTree.ply === reportPly + 1 (same as EvalGraph / explanations).
 */
import { positionKey } from "@/api/chessApi";
import { ROOT_ID, useGameTree, type TreeNode } from "@/state/gameTree";
import { useGameAnalysis } from "@/state/gameAnalysis";
import { useLinePlayer } from "@/state/linePlayer";

const CLASS_ALIASES: Record<string, string[]> = {
  blunder: ["blunder"],
  mistake: ["mistake"],
  miss: ["miss"],
  inaccuracy: ["inaccuracy"],
  brilliant: ["brilliant"],
  great: ["great"],
  // Broad “error / key moment” asks prefer the worst classes first.
  error: ["blunder", "mistake", "miss", "inaccuracy"],
  moment: ["blunder", "mistake", "miss", "brilliant", "great", "inaccuracy"],
};

/** Classification / key-moment language that should jump the board in Game Review. */
const CLASS_ASK =
  /\b(blunders?|blundered|mistakes?|miss(?:es|ed)?|inaccurac(?:y|ies)|brillian(?:t|cy)|great\s+moves?|key\s+moments?|critical\s+moments?|went\s+wrong|errors?)\b/i;

type ReviewMove = {
  ply: number;
  primary?: string;
  classification?: string;
  mover?: string;
  san?: string | null;
  played_san?: string | null;
  node_id?: string | null;
};

type ReviewReport = {
  critical_moments?: ReviewMove[];
  moves?: ReviewMove[];
};

export function goToReviewPly(reportPly: number): TreeNode | null {
  const { nodes, goTo } = useGameTree.getState();
  const targetPly = reportPly + 1;
  let id = ROOT_ID;
  while (true) {
    const node = nodes[id];
    if (!node) return null;
    if (node.ply === targetPly) {
      useLinePlayer.getState().close();
      goTo(id);
      return node;
    }
    const child = node.children[0];
    if (!child) return null;
    id = child;
  }
}

function wantedClasses(question: string): string[] {
  const q = question.toLowerCase();
  if (/\bblunder/.test(q)) return CLASS_ALIASES.blunder;
  if (/\bmistake/.test(q)) return CLASS_ALIASES.mistake;
  if (/\bmiss(?:es|ed|ing)?\b/.test(q) || /\bmissed\b/.test(q)) return CLASS_ALIASES.miss;
  if (/\binaccurac/.test(q)) return CLASS_ALIASES.inaccuracy;
  if (/\bbrillian/.test(q)) return CLASS_ALIASES.brilliant;
  if (/\bgreat\s+moves?\b/.test(q)) return CLASS_ALIASES.great;
  if (/\b(key|critical)\s+moments?\b/.test(q) || /\bwent\s+wrong\b/.test(q) || /\berrors?\b/.test(q)) {
    return CLASS_ALIASES.moment;
  }
  return CLASS_ALIASES.error;
}

function wantedSide(question: string, playerColor?: "white" | "black"): "white" | "black" | null {
  const q = question.toLowerCase();
  if (/\bblack\b/.test(q)) return "black";
  if (/\bwhite\b/.test(q)) return "white";
  // "my blunder" / "where did I blunder" → player's color (board orientation).
  if (/\b(?:i|my|me)\b/.test(q)) return playerColor ?? null;
  return null;
}

function moveClass(m: ReviewMove): string {
  return (m.primary || m.classification || "").toLowerCase();
}

function moveSide(m: ReviewMove): "white" | "black" | null {
  const raw = (m.mover || "").toLowerCase();
  if (raw === "white" || raw === "black") return raw;
  // Report ply 0 = White's first move.
  if (typeof m.ply === "number") return m.ply % 2 === 0 ? "white" : "black";
  return null;
}

/**
 * If this review question is about locating key moments / blunders / mistakes,
 * jump to the first matching reviewed move and return that tree node.
 */
export function navigateReviewMomentFromQuestion(
  question: string,
  opts?: { playerColor?: "white" | "black" },
): TreeNode | null {
  const q = question.trim();
  if (!q || !CLASS_ASK.test(q)) return null;

  const report = (useGameAnalysis.getState().job?.result?.review_report ?? null) as ReviewReport | null;
  if (!report) return null;

  const classes = new Set(wantedClasses(q));
  const side = wantedSide(q, opts?.playerColor);

  const pool: ReviewMove[] = [...(report.critical_moments ?? []), ...(report.moves ?? [])];

  const seen = new Set<number>();
  const matches: ReviewMove[] = [];
  for (const m of pool) {
    if (typeof m.ply !== "number" || seen.has(m.ply)) continue;
    const cls = moveClass(m);
    if (!cls || !classes.has(cls)) continue;
    if (side) {
      const ms = moveSide(m);
      if (ms && ms !== side) continue;
    }
    seen.add(m.ply);
    matches.push(m);
  }

  matches.sort((a, b) => a.ply - b.ply);
  const first = matches[0];
  if (!first) return null;
  return goToReviewPly(first.ply);
}

/** True when workspace actions already moved the board. */
export function workspaceDidNavigate(
  results: Array<{ ok: boolean; action: { type: string } }>,
): boolean {
  return results.some(
    (r) =>
      r.ok &&
      ["go_start", "go_end", "go_relative", "go_ply", "go_move", "show_line"].includes(r.action.type),
  );
}

export function nodeSnapshot(node: TreeNode) {
  return {
    nodeId: node.id,
    fen: node.fen,
    positionKey: positionKey(node.position),
  };
}
