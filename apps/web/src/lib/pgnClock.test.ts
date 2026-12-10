import { describe, expect, it } from "vitest";
import { STARTPOS } from "@/api/chessApi";
import { type TreeNode, useGameTree } from "@/state/gameTree";
import { clocksAtNode, formatPgnClock, readPgnClock, startingPgnClock, withoutPgnClock } from "./pgnClock";

describe("PGN clocks", () => {
  it("formats clock annotations and preserves prose in the move comment", () => {
    const comment = "Controls the center. [%clk 0:09:36.2]";
    expect(formatPgnClock(readPgnClock(comment))).toBe("9:36");
    expect(withoutPgnClock(comment)).toBe("Controls the center.");
    expect(formatPgnClock(readPgnClock("[%clk 0:00:00]"))).toBe("0:00");
    expect(formatPgnClock(readPgnClock("[%clk 1:02:03]"))).toBe("1:02:03");
    expect(formatPgnClock(readPgnClock("[%clk 0:09:66]"))).toBe("--:--");
  });

  it("uses only clock annotations on the selected move's ancestry", () => {
    const root = useGameTree.getState().nodes.root;
    const move = (id: string, parentId: string, next: "w" | "b", seconds: string): TreeNode => ({
      ...root, id, parentId, move: { uci: "e2e4", san: "e4" },
      fen: STARTPOS.replace(" w ", ` ${next} `), comment: `[%clk ${seconds}]`,
    });
    const white = move("white", "root", "b", "0:09:36");
    const black = move("black", "white", "w", "0:09:41");
    const side = move("side", "white", "w", "0:09:17");
    const nodes = { root, white, black, side };
    const initial = startingPgnClock("600+5", nodes);
    expect(clocksAtNode(root, nodes, initial)).toEqual({ white: 600, black: 600 });
    expect(clocksAtNode(white, nodes, initial)).toEqual({ white: 576, black: 600 });
    expect(clocksAtNode(black, nodes, initial)).toEqual({ white: 576, black: 581 });
    expect(clocksAtNode(side, nodes, initial)).toEqual({ white: 576, black: 557 });
    expect(startingPgnClock("600+5", { root })).toBeUndefined();
  });
});
