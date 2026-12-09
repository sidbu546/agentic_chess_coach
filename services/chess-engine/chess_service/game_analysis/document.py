"""Validated full-game representation for analysis jobs."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Sequence

import chess

from ..errors import ContractError
from ..rules.pgn import InvalidPgn, parse_pgn
from .identity import game_id_for, position_key, revision_id_for


class InvalidGameDocument(ContractError):
    def __init__(self, message: str, details: dict | None = None):
        super().__init__("invalid_request", message, 422, details)


@dataclass(frozen=True)
class GamePly:
    """One ply on the selected analysis branch (actual game moves by default)."""

    ply: int
    node_id: str | None
    move_uci: str | None  # None for the starting position row
    move_san: str | None
    fen_before: str
    fen_after: str
    position_before: dict[str, Any]  # PositionRef
    position_after: dict[str, Any]
    position_key_before: str
    position_key_after: str
    is_actual_game_move: bool
    is_mainline: bool


@dataclass
class ValidatedGameDocument:
    game_id: str
    revision_id: str
    branch_id: str
    start_fen: str
    headers: dict[str, str]
    result: str
    mainline_uci: tuple[str, ...]
    plies: list[GamePly]  # includes start (ply 0) + each move
    source: str  # "pgn" | "moves" | "fen"

    def position_count(self) -> int:
        return len(self.plies)

    def move_count(self) -> int:
        return max(0, len(self.plies) - 1)

    def as_wire(self) -> dict[str, Any]:
        return {
            "game_id": self.game_id,
            "revision_id": self.revision_id,
            "branch_id": self.branch_id,
            "start_fen": self.start_fen,
            "headers": self.headers,
            "result": self.result,
            "mainline_uci": list(self.mainline_uci),
            "move_count": self.move_count(),
            "position_count": self.position_count(),
            "source": self.source,
        }


def _board_from_fen(fen: str) -> chess.Board:
    try:
        return chess.Board(fen)
    except ValueError as exc:
        raise InvalidGameDocument(f"Invalid start FEN: {exc}") from exc


def _plies_from_moves(
    *,
    start_fen: str,
    moves: Sequence[str],
    headers: dict[str, str],
    result: str,
    source: str,
    branch_id: str = "mainline",
    node_ids: Sequence[str | None] | None = None,
    is_actual: bool = True,
) -> ValidatedGameDocument:
    board = _board_from_fen(start_fen)
    start = board.fen()
    uci_list: list[str] = []
    plies: list[GamePly] = []
    history: list[str] = []

    def pref(hist: list[str]) -> dict[str, Any]:
        return {"start_fen": start, "moves": list(hist)}

    plies.append(
        GamePly(
            ply=0,
            node_id="root",
            move_uci=None,
            move_san=None,
            fen_before=start,
            fen_after=start,
            position_before=pref([]),
            position_after=pref([]),
            position_key_before=position_key(start_fen=start, moves=[]),
            position_key_after=position_key(start_fen=start, moves=[]),
            is_actual_game_move=False,
            is_mainline=True,
        )
    )

    for i, raw in enumerate(moves):
        uci = str(raw).strip()
        try:
            move = chess.Move.from_uci(uci)
        except ValueError as exc:
            raise InvalidGameDocument(f"Illegal or unparseable move at index {i}: {uci}") from exc
        if move not in board.legal_moves:
            raise InvalidGameDocument(
                f"Illegal move at ply {i + 1}: {uci}",
                {"fen": board.fen(), "move": uci},
            )
        fen_before = board.fen()
        san = board.san(move)
        board.push(move)
        fen_after = board.fen()
        history.append(uci)
        uci_list.append(uci)
        node_id = None
        if node_ids is not None and i < len(node_ids):
            node_id = node_ids[i]
        plies.append(
            GamePly(
                ply=i + 1,
                node_id=node_id or f"m{i + 1}",
                move_uci=uci,
                move_san=san,
                fen_before=fen_before,
                fen_after=fen_after,
                position_before=pref(history[:-1]),
                position_after=pref(history),
                position_key_before=position_key(start_fen=start, moves=history[:-1]),
                position_key_after=position_key(start_fen=start, moves=history),
                is_actual_game_move=is_actual,
                is_mainline=branch_id == "mainline",
            )
        )

    gid = game_id_for(start_fen=start, mainline_uci=uci_list, headers=headers)
    rid = revision_id_for(game_id=gid, mainline_uci=uci_list, branch_id=branch_id)
    return ValidatedGameDocument(
        game_id=gid,
        revision_id=rid,
        branch_id=branch_id,
        start_fen=start,
        headers=dict(headers),
        result=result,
        mainline_uci=tuple(uci_list),
        plies=plies,
        source=source,
    )


def build_game_document(request: dict[str, Any]) -> ValidatedGameDocument:
    """Build a validated document from PGN, explicit moves, or start FEN only."""
    branch_id = str(request.get("branch_id") or "mainline")
    if request.get("pgn"):
        try:
            parsed = parse_pgn(str(request["pgn"]))
        except InvalidPgn as exc:
            raise InvalidGameDocument(str(exc)) from exc
        by_id = {n.id: n for n in parsed.nodes}
        main_nodes = [by_id[i] for i in parsed.mainline if i in by_id]
        if branch_id != "mainline":
            # Explicit alternate branch: list of node ids from rootward path.
            path = request.get("branch_node_ids")
            if not isinstance(path, list) or not path:
                raise InvalidGameDocument("branch_node_ids required when branch_id is not mainline")
            try:
                main_nodes = [by_id[i] for i in path]
            except KeyError as exc:
                raise InvalidGameDocument(f"Unknown branch node: {exc}") from exc
        moves = [n.move.uci() for n in main_nodes]
        node_ids = [n.id for n in main_nodes]
        actual = branch_id == "mainline"
        return _plies_from_moves(
            start_fen=parsed.start_fen,
            moves=moves,
            headers=parsed.headers,
            result=parsed.result,
            source="pgn",
            branch_id=branch_id,
            node_ids=node_ids,
            is_actual=actual,
        )

    start_fen = str(request.get("start_fen") or chess.STARTING_FEN)
    moves = request.get("moves") or []
    if not isinstance(moves, list):
        raise InvalidGameDocument("moves must be a list of UCI strings")
    headers = request.get("headers") or {}
    if not isinstance(headers, dict):
        raise InvalidGameDocument("headers must be an object")
    result = str(request.get("result") or "*")
    source = "moves" if moves else "fen"
    return _plies_from_moves(
        start_fen=start_fen,
        moves=[str(m) for m in moves],
        headers={str(k): str(v) for k, v in headers.items()},
        result=result,
        source=source,
        branch_id=branch_id,
        is_actual=branch_id == "mainline",
    )
