import { Box, Menu, Text } from "@mantine/core";
import { IconArrowBigUpLines, IconTrash } from "@tabler/icons-react";
import { useEffect, useMemo, useRef, useState, type MouseEvent, type ReactNode } from "react";
import { withoutPgnClock } from "@/lib/pgnClock";
import { ClassGlyph } from "@/review/ClassGlyph";
import { classMeta } from "@/review/classifications";
import { useGameAnalysis } from "@/state/gameAnalysis";
import { isMainline, moveNumber, ROOT_ID, useGameTree, type TreeNode } from "@/state/gameTree";
import { useUi } from "@/state/ui";

// Standard NAG glyphs ($1..$6) with En Croissant-like colors.
const NAGS: Record<number, { glyph: string; color: string }> = {
  1: { glyph: "!", color: "var(--mantine-color-teal-5)" },
  2: { glyph: "?", color: "var(--mantine-color-orange-5)" },
  3: { glyph: "!!", color: "var(--mantine-color-cyan-5)" },
  4: { glyph: "??", color: "var(--mantine-color-red-6)" },
  5: { glyph: "!?", color: "var(--mantine-color-lime-5)" },
  6: { glyph: "?!", color: "var(--mantine-color-yellow-5)" },
};

/** Chess.com-style: tint SAN + show badge for these review classes only. */
const NOTATION_HIGHLIGHT = new Set([
  "brilliant",
  "great",
  "inaccuracy",
  "mistake",
  "miss",
  "blunder",
]);

/** Figurine piece letters → unicode (Chess.com-style notation). */
const FIGURINE: Record<string, string> = {
  K: "♔",
  Q: "♕",
  R: "♖",
  B: "♗",
  N: "♘",
};

function figurineSan(san: string): string {
  const piece = san[0];
  if (piece && FIGURINE[piece]) return FIGURINE[piece] + san.slice(1);
  return san;
}

interface MenuState {
  nodeId: string;
  x: number;
  y: number;
}

export function MoveTree() {
  const nodes = useGameTree((s) => s.nodes);
  const currentId = useGameTree((s) => s.currentId);
  const result = useGameTree((s) => s.result);
  const goTo = useGameTree((s) => s.goTo);
  const workspaceMode = useUi((s) => s.workspaceMode);
  const reviewReport = useGameAnalysis((s) => s.job?.result?.review_report);
  const [menu, setMenu] = useState<MenuState | null>(null);
  const rootFen = nodes[ROOT_ID].fen;
  const activeRef = useRef<HTMLButtonElement | null>(null);

  const reviewByParentPly = useMemo(() => {
    const map = new Map<number, string>();
    const moves = (reviewReport as { moves?: Array<{ ply: number; primary: string }> } | undefined)?.moves;
    if (!moves) return map;
    for (const m of moves) map.set(m.ply, m.primary);
    return map;
  }, [reviewReport]);

  useEffect(() => {
    activeRef.current?.scrollIntoView({ block: "nearest", inline: "nearest" });
  }, [currentId]);

  const openMenu = (nodeId: string, e: MouseEvent) => {
    e.preventDefault();
    setMenu({ nodeId, x: e.clientX, y: e.clientY });
  };

  const moveButton = (n: TreeNode, opts?: { showNumber?: boolean; ellipsis?: boolean }) => {
    const mn = moveNumber(rootFen, n.ply);
    const nag = n.nags.map((x) => NAGS[x]).find(Boolean);
    const reviewClass = workspaceMode === "review" ? reviewByParentPly.get(n.ply - 1) : undefined;
    const reviewMeta = reviewClass ? classMeta(reviewClass) : null;
    const highlight = !!reviewClass && NOTATION_HIGHLIGHT.has(reviewClass);
    const active = n.id === currentId;
    const color = !active && highlight && reviewMeta ? reviewMeta.color : undefined;

    return (
      <button
        type="button"
        key={n.id}
        ref={active ? activeRef : undefined}
        className="move-btn"
        data-active={active || undefined}
        style={color ? { color } : undefined}
        onClick={() => goTo(n.id)}
        onContextMenu={(e) => openMenu(n.id, e)}
      >
        {opts?.showNumber && (
          <span className="move-btn-num">
            {mn.number}
            {opts.ellipsis || !mn.white ? "..." : "."}
          </span>
        )}
        {highlight && reviewClass && (
          <span className="review-class-glyph">
            <ClassGlyph cls={reviewClass} size={14} title={`KnightLife: ${reviewMeta!.label}`} />
          </span>
        )}
        <span className="move-san">{figurineSan(n.move!.san)}</span>
        {nag && !highlight && (
          <span className="move-nag" style={{ color: nag.color }} title="PGN annotation">
            {nag.glyph}
          </span>
        )}
      </button>
    );
  };

  /** Side lines: compact inline number + moves (Chess.com variation style). */
  const variationLine = (startId: string, depth: number): ReactNode[] => {
    const out: ReactNode[] = [];
    let id: string | undefined = startId;
    let forceNumber = true;
    while (id) {
      const n: TreeNode = nodes[id];
      const mn = moveNumber(rootFen, n.ply);
      out.push(moveButton(n, { showNumber: forceNumber || mn.white, ellipsis: forceNumber && !mn.white }));
      forceNumber = false;
      const comment = withoutPgnClock(n.comment);
      if (comment) {
        out.push(
          <span key={`c${n.id}`} className="move-comment">
            {comment}
          </span>,
        );
        forceNumber = true;
      }
      const parent = nodes[n.parentId!];
      if (parent.children[0] === n.id && parent.children.length > 1) {
        for (const alt of parent.children.slice(1)) {
          out.push(
            <Box key={`v${alt}`} className="variation" data-depth={Math.min(depth + 1, 4)}>
              {variationLine(alt, depth + 1)}
            </Box>,
          );
        }
        forceNumber = true;
      }
      id = n.children[0];
    }
    return out;
  };

  const siblingVariations = (n: TreeNode, depth: number): ReactNode[] => {
    const parent = n.parentId ? nodes[n.parentId] : null;
    if (!parent || parent.children[0] !== n.id || parent.children.length < 2) return [];
    return parent.children.slice(1).map((alt) => (
      <Box key={`v${alt}`} className="variation" data-depth={Math.min(depth + 1, 4)}>
        {variationLine(alt, depth + 1)}
      </Box>
    ));
  };

  /** Main line as Chess.com rows: number | white | black. */
  const mainlineRows = (): ReactNode[] => {
    const out: ReactNode[] = [];
    let id: string | undefined = nodes[ROOT_ID].children[0];
    while (id) {
      const whiteOrFirst: TreeNode = nodes[id];
      const mn = moveNumber(rootFen, whiteOrFirst.ply);
      const whiteOrFirstComment = withoutPgnClock(whiteOrFirst.comment);

      if (mn.white) {
        const blackId: string | undefined = whiteOrFirst.children[0];
        const black: TreeNode | undefined = blackId ? nodes[blackId] : undefined;
        const blackComment = withoutPgnClock(black?.comment);
        const afterWhite = siblingVariations(whiteOrFirst, 0);
        const afterBlack = black ? siblingVariations(black, 0) : [];

        out.push(
          <div key={`r${whiteOrFirst.id}`} className="move-row">
            <span className="move-number">{mn.number}</span>
            <div className="move-cell">{moveButton(whiteOrFirst)}</div>
            <div className="move-cell">{black ? moveButton(black) : null}</div>
          </div>,
        );
        out.push(...afterWhite);
        if (whiteOrFirstComment) {
          out.push(
            <div key={`c${whiteOrFirst.id}`} className="move-comment-row">
              {whiteOrFirstComment}
            </div>,
          );
        }
        out.push(...afterBlack);
        if (black && blackComment) {
          out.push(
            <div key={`c${black.id}`} className="move-comment-row">
              {blackComment}
            </div>,
          );
        }
        id = black?.children[0];
      } else {
        // Mainline starts on Black's move (non-standard start).
        out.push(
          <div key={`r${whiteOrFirst.id}`} className="move-row">
            <span className="move-number">{mn.number}</span>
            <div className="move-cell move-cell--empty" />
            <div className="move-cell">{moveButton(whiteOrFirst)}</div>
          </div>,
        );
        out.push(...siblingVariations(whiteOrFirst, 0));
        if (whiteOrFirstComment) {
          out.push(
            <div key={`c${whiteOrFirst.id}`} className="move-comment-row">
              {whiteOrFirstComment}
            </div>,
          );
        }
        id = whiteOrFirst.children[0];
      }
    }
    return out;
  };

  const first = nodes[ROOT_ID].children[0];
  const menuNode = menu ? nodes[menu.nodeId] : undefined;
  const onMainline = menuNode ? isMainline(nodes, menuNode.id) : true;

  return (
    <Box className="move-tree">
      {first ? (
        <>
          {mainlineRows()}
          {result !== "*" && (
            <Text component="div" fw={700} className="move-result" size="sm">
              {result}
            </Text>
          )}
        </>
      ) : (
        <Text c="dimmed" size="sm" p="xs">
          No moves yet. Play a move on the board, or import a PGN.
        </Text>
      )}

      <Menu opened={!!menu} onChange={(o) => !o && setMenu(null)} position="bottom-start" withinPortal shadow="md">
        <Menu.Target>
          <div style={{ position: "fixed", left: menu?.x ?? 0, top: menu?.y ?? 0, width: 1, height: 1 }} />
        </Menu.Target>
        <Menu.Dropdown>
          <Menu.Item
            leftSection={<IconArrowBigUpLines size={16} />}
            disabled={onMainline}
            onClick={() => menu && useGameTree.getState().promoteToMainline(menu.nodeId)}
          >
            Promote to main line
          </Menu.Item>
          <Menu.Item
            color="red"
            leftSection={<IconTrash size={16} />}
            onClick={() => menu && useGameTree.getState().deleteNode(menu.nodeId)}
          >
            Delete from here
          </Menu.Item>
        </Menu.Dropdown>
      </Menu>
    </Box>
  );
}
