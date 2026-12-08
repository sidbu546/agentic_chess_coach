"""PGN parsing: one game as a move tree with variations."""
from __future__ import annotations

import io
from dataclasses import dataclass, field

import chess
import chess.pgn

RESULTS = ("1-0", "0-1", "1/2-1/2")
UNKNOWN_RESULT = "*"


class InvalidPgn(ValueError):
    """The text holds no game, or the game has a move that cannot be played."""


@dataclass(frozen=True)
class MoveNode:
    """One move in the tree, with everything needed to rebuild the position after it."""

    id: str
    parent_id: str | None
    ply: int
    move: chess.Move
    san: str
    fen_after: str
    history: tuple[str, ...]
    is_mainline: bool
    comment: str | None
    nags: tuple[int, ...]
    children: list[str] = field(default_factory=list)


@dataclass(frozen=True)
class ParsedGame:
    headers: dict[str, str]
    start_fen: str
    result: str
    nodes: list[MoveNode]
    mainline: list[str]


def parse_pgn(text: str) -> ParsedGame:
    """Parse the first game in `text`.

    Nodes are numbered n1, n2, ... in depth-first order: a move, then everything
    that follows it, then its sibling variations. The first child of a node is its
    main continuation.
    """
    game = chess.pgn.read_game(io.StringIO(text))
    if game is None:
        raise InvalidPgn("No game found in PGN.")
    if game.errors:
        raise InvalidPgn(str(game.errors[0]))

    start = game.board()
    start_ply = game.ply()
    nodes: list[MoveNode] = []
    by_id: dict[str, MoveNode] = {}

    # Depth-first with an explicit stack, so a long game cannot hit the recursion limit.
    # Each frame: (remaining children, parent id, parent on the main line, board before, moves so far).
    stack = [(iter(enumerate(game.variations)), None, True, start, ())]
    while stack:
        children, parent_id, parent_on_mainline, board, moves = stack[-1]
        try:
            index, child = next(children)
        except StopIteration:
            stack.pop()
            continue
        after = board.copy(stack=False)
        after.push(child.move)
        history = moves + (child.move.uci(),)
        node = MoveNode(
            id=f"n{len(nodes) + 1}",
            parent_id=parent_id,
            ply=start_ply + len(history),
            move=child.move,
            san=board.san(child.move),
            fen_after=after.fen(),
            history=history,
            is_mainline=parent_on_mainline and index == 0,
            comment=(getattr(child, "comment", None) or None),
            nags=tuple(sorted(getattr(child, "nags", ()) or ())),
        )
        nodes.append(node)
        by_id[node.id] = node
        if parent_id is not None:
            by_id[parent_id].children.append(node.id)
        stack.append((iter(enumerate(child.variations)), node.id, node.is_mainline, after, history))

    result = game.headers.get("Result")
    return ParsedGame(
        headers=dict(game.headers),
        start_fen=start.fen(),
        result=result if result in RESULTS else UNKNOWN_RESULT,
        nodes=nodes,
        mainline=[node.id for node in nodes if node.is_mainline],
    )
