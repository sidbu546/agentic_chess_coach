import { describe, expect, it } from "vitest";
import { previewPgnGames, splitPgnGames } from "./pgnGames";

describe("splitPgnGames", () => {
  it("returns a single game unchanged", () => {
    const pgn = '[Event "One"]\n\n1. e4 e5 *\n';
    expect(splitPgnGames(pgn)).toHaveLength(1);
  });

  it("splits multi-game PGN on Event headers", () => {
    const pgn = '[Event "One"]\n\n1. e4 e5 *\n\n[Event "Two"]\n\n1. d4 d5 *\n';
    const games = splitPgnGames(pgn);
    expect(games).toHaveLength(2);
    expect(games[0]).toContain("One");
    expect(games[1]).toContain("Two");
  });

  it("preview exposes player names", () => {
    const prev = previewPgnGames('[Event "X"]\n[White "A"]\n[Black "B"]\n\n1. e4 *\n');
    expect(prev[0].white).toBe("A");
    expect(prev[0].black).toBe("B");
  });
});
