import { beforeEach, describe, expect, it } from "vitest";
import type { CoachLine, WorkspaceAction } from "@/coach/types";
import { ROOT_ID, useGameTree } from "./gameTree";
import { useLinePlayer } from "./linePlayer";
import { applyWorkspaceActions } from "./workspaceActions";

const START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";

function step(san: string, uci: string, fen: string) {
  return { san, uci, fen, state: "ongoing" as const, in_check: false, winner: null };
}

function seedMainline() {
  const tree = useGameTree.getState();
  tree.reset(START);
  const moves = [
    { uci: "e2e4", san: "e4", fen: "rnbqkbnr/pppppppp/8/8/4P3/8/PPPP1PPP/RNBQKBNR b KQkq - 0 1" },
    { uci: "c7c5", san: "c5", fen: "rnbqkbnr/pp1ppppp/8/2p5/4P3/8/PPPP1PPP/RNBQKBNR w KQkq - 0 2" },
    { uci: "g1f3", san: "Nf3", fen: "rnbqkbnr/pp1ppppp/8/2p5/4P3/5N2/PPPP1PPP/RNBQKB1R b KQkq - 1 2" },
  ];
  let parent = ROOT_ID;
  const ids: string[] = [ROOT_ID];
  for (const m of moves) {
    const pos = {
      start_fen: START,
      moves: moves.slice(0, ids.length).map((x) => x.uci),
    };
    parent = tree.addMove(parent, { uci: m.uci, san: m.san }, pos, m.fen);
    ids.push(parent);
  }
  tree.end();
  return { tree: useGameTree.getState(), ids, gameVersion: useGameTree.getState().gameVersion };
}

describe("applyWorkspaceActions", () => {
  beforeEach(() => {
    useGameTree.getState().reset(START);
    useLinePlayer.getState().close();
  });

  it("navigates to historical ply without deleting later moves", () => {
    const { ids, gameVersion } = seedMainline();
    const action: WorkspaceAction = {
      type: "go_move",
      ply: 1,
      target_ply: 1,
      from_node_id: ids[3],
      expected_game_version: gameVersion,
      label: "after White's move 1",
    };
    const [r] = applyWorkspaceActions([action], []);
    expect(r.ok).toBe(true);
    const tree = useGameTree.getState();
    expect(tree.currentId).toBe(ids[1]);
    expect(Object.keys(tree.nodes).length).toBeGreaterThanOrEqual(4);
  });

  it("uses request-time target_ply for relative nav even if selection changed", () => {
    const { ids, gameVersion } = seedMainline();
    // Player asked at end (ply 3); meanwhile jumped to ply 1.
    useGameTree.getState().goTo(ids[1]);
    const action: WorkspaceAction = {
      type: "go_relative",
      delta: -1,
      target_ply: 2,
      from_node_id: ids[3],
      expected_game_version: gameVersion,
      label: "back 1 move",
    };
    const [r] = applyWorkspaceActions([action], []);
    expect(r.ok).toBe(true);
    expect(useGameTree.getState().nodes[useGameTree.getState().currentId].ply).toBe(2);
  });

  it("rejects stale game versions but not mere node selection changes", () => {
    const { gameVersion } = seedMainline();
    const stale: WorkspaceAction = {
      type: "go_start",
      expected_game_version: gameVersion - 1,
      label: "start",
    };
    expect(applyWorkspaceActions([stale], [])[0].ok).toBe(false);

    useGameTree.getState().start();
    const ok: WorkspaceAction = {
      type: "go_end",
      from_node_id: ROOT_ID,
      expected_game_version: gameVersion,
      label: "end",
    };
    expect(applyWorkspaceActions([ok], [])[0].ok).toBe(true);
  });

  it("shows embedded previously discussed variation and preserves mainline", () => {
    const { gameVersion } = seedMainline();
    const before = Object.keys(useGameTree.getState().nodes).length;
    const line: CoachLine = {
      title: "Bg5 idea",
      start_fen: useGameTree.getState().nodes[useGameTree.getState().currentId].fen,
      steps: [
        step("Bg5", "c1g5", "x"),
        step("e6", "e7e6", "y"),
      ],
      variation_id: "var_test1",
    };
    const action: WorkspaceAction = {
      type: "show_line",
      variation_id: "var_test1",
      line,
      expected_game_version: gameVersion,
      label: "Bg5 idea",
    };
    const [r] = applyWorkspaceActions([action], [], [line]);
    expect(r.ok).toBe(true);
    expect(useLinePlayer.getState().line?.variation_id).toBe("var_test1");
    expect(Object.keys(useGameTree.getState().nodes).length).toBe(before);
  });

  it("fails show_line when no resolvable variation", () => {
    const { gameVersion } = seedMainline();
    const [r] = applyWorkspaceActions(
      [{ type: "show_line", expected_game_version: gameVersion, label: "missing" }],
      [],
      [],
    );
    expect(r.ok).toBe(false);
  });

  it("closes variation playback", () => {
    const { gameVersion, ids } = seedMainline();
    const line: CoachLine = {
      title: "line",
      start_fen: useGameTree.getState().nodes[ids[1]].fen,
      steps: [step("c5", "c7c5", "z")],
      variation_id: "var_x",
    };
    applyWorkspaceActions(
      [{ type: "show_line", variation_id: "var_x", line, expected_game_version: gameVersion }],
      [],
    );
    expect(useLinePlayer.getState().line).not.toBeNull();
    const [r] = applyWorkspaceActions([{ type: "close_line", expected_game_version: gameVersion }], []);
    expect(r.ok).toBe(true);
    expect(useLinePlayer.getState().line).toBeNull();
  });

  it("does nothing for empty actions (investigation without navigation)", () => {
    seedMainline();
    const id = useGameTree.getState().currentId;
    expect(applyWorkspaceActions([], [])).toEqual([]);
    expect(useGameTree.getState().currentId).toBe(id);
  });
});
