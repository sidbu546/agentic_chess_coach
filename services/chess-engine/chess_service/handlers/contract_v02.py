"""Serialization of rules-layer results into the v0.2 wire contract.

Two kinds of code live here:

1. Plain formatting: names for colours and pieces, and the JSON shape of positions,
   moves, status, material and facts.

2. v0.2 compatibility semantics: which internal relations the contract calls a
   `pin` or an `xray`. These selections are part of the published contract and are
   reproduced exactly; the rules layer underneath does not know about them.
   See "Known compatibility debt" in the service README.
"""
from __future__ import annotations

import chess

from ..rules import material, moves, relations, structure
from ..rules.board import history
from ..rules.relations import Alignment, Hanging, Placed
from ..rules.status import GameStatus

COLOR = {chess.WHITE: "white", chess.BLACK: "black"}
PIECE_TYPE = {
    chess.KING: "king", chess.QUEEN: "queen", chess.ROOK: "rook",
    chess.BISHOP: "bishop", chess.KNIGHT: "knight", chess.PAWN: "pawn",
}
COLOR_BY_NAME = {name: color for color, name in COLOR.items()}
PIECE_TYPE_BY_NAME = {name: piece_type for piece_type, name in PIECE_TYPE.items()}


# ---------------------------------------------------------------- formatting

def piece(placed: Placed) -> dict:
    return {"square": chess.square_name(placed.square), "type": PIECE_TYPE[placed.piece_type],
            "color": COLOR[placed.color]}


def move(board: chess.Board, legal_move: chess.Move) -> dict:
    """A legal move in both notations. `board` is the position the move is played from."""
    return {"uci": legal_move.uci(), "san": moves.san(board, legal_move)}


def position_ref(board: chess.Board) -> dict:
    start_fen, played = history(board)
    return {"start_fen": start_fen, "moves": played}


def position(board: chess.Board) -> dict:
    return {"fen": board.fen(), "side_to_move": COLOR[board.turn],
            "fullmove_number": board.fullmove_number, "halfmove_clock": board.halfmove_clock,
            "ply": len(board.move_stack)}


def status(game_status: GameStatus) -> dict:
    return {"state": game_status.state, "is_game_over": game_status.is_game_over,
            "in_check": game_status.in_check,
            "winner": None if game_status.winner is None else COLOR[game_status.winner],
            "claimable_draws": list(game_status.claimable_draws)}


def material_summary(board: chess.Board) -> dict:
    def count(color: chess.Color) -> dict:
        return {PIECE_TYPE[piece_type]: n for piece_type, n in material.counts(board, color).items()}
    return {"white": count(chess.WHITE), "black": count(chess.BLACK), "balance_cp": material.balance(board)}


# ---------------------------------------------------------------- v0.2 compatibility semantics

def is_v02_pin(alignment: Alignment) -> bool:
    """What v0.2 reports as a PinFact.

    Absolute pins, plus "relative pins": an enemy slider looking through a piece at
    a nominally more valuable piece of the same side. The contract describes the
    relative case as "moving is legal but loses material on the ray". That is not
    established here or anywhere else in this service: the fact only records the
    alignment and the value ordering. The slider's own value, defenders, and
    whether the piece in front can simply capture the slider are all ignored.
    """
    if not alignment.shields_own_piece:
        return False
    return alignment.is_absolute_pin or (
        material.NOMINAL_VALUE[alignment.behind.piece_type] > material.NOMINAL_VALUE[alignment.front.piece_type]
    )


def is_v02_xray(alignment: Alignment) -> bool:
    """What v0.2 reports as an XrayFact: own piece in front, enemy non-pawn behind."""
    return alignment.masks_enemy_piece and alignment.behind.piece_type != chess.PAWN


# ---------------------------------------------------------------- facts

def _pin_fact(alignment: Alignment) -> dict:
    return {"kind": "pin", "pinned": piece(alignment.front), "pinner": piece(alignment.slider),
            "shielded": piece(alignment.behind), "absolute": alignment.is_absolute_pin,
            "ray": [chess.square_name(square) for square in alignment.squares]}


def _xray_fact(alignment: Alignment) -> dict:
    return {"kind": "xray", "attacker": piece(alignment.slider), "blocker": piece(alignment.front),
            "target": piece(alignment.behind)}


def _hanging_fact(hanging: Hanging) -> dict:
    return {"kind": "hanging", "piece": piece(hanging.piece),
            "attackers": [piece(attacker) for attacker in hanging.attackers]}


def fact(relation: Alignment | Hanging) -> dict:
    """The wire fact for one relation used as evidence. Alignments are reported as pins."""
    return _hanging_fact(relation) if isinstance(relation, Hanging) else _pin_fact(relation)


def v02_pins(board: chess.Board) -> list[Alignment]:
    """The alignments v0.2 reports as pins, in fact order."""
    return [alignment for alignment in relations.alignments(board) if is_v02_pin(alignment)]


def check_facts(board: chess.Board) -> list[dict]:
    checking = relations.checkers(board)
    if not checking:
        return []
    king = piece(relations.placed(board, board.king(board.turn)))
    return [{"kind": "check", "checker": piece(relations.placed(board, square)), "king": king}
            for square in checking]


def _file_facts(board: chess.Board) -> list[dict]:
    out = []
    for pawns in structure.file_pawns(board):
        name = chess.FILE_NAMES[pawns.file]
        if pawns.is_open:
            out.append({"kind": "open_file", "file": name})
        elif pawns.semi_open_for is not None:
            out.append({"kind": "semi_open_file", "file": name, "open_for": COLOR[pawns.semi_open_for]})
    return out


def facts(board: chess.Board) -> list[dict]:
    """Every v0.2 fact for the position: checks, pins, x-rays, hanging pieces, files."""
    aligned = relations.alignments(board)
    return (
        check_facts(board)
        + [_pin_fact(alignment) for alignment in aligned if is_v02_pin(alignment)]
        + [_xray_fact(alignment) for alignment in aligned if is_v02_xray(alignment)]
        + [_hanging_fact(hanging) for hanging in relations.hanging_pieces(board)]
        + _file_facts(board)
    )


# ---------------------------------------------------------------- per-piece view

def pieces(board: chess.Board) -> list[dict]:
    """Per-piece view, a1 to h8. Geometry (`attacks`) and legality (`legal_moves`) stay separate."""
    # One pin per piece on the wire. When a piece is reported as pinned along two
    # lines, the last one in fact order is shown, as the contract reference does.
    pin_by_square = {alignment.front.square: alignment for alignment in v02_pins(board)}
    out = []
    for square in sorted(relations.occupied_squares(board)):
        here = relations.placed(board, square)
        pin = pin_by_square.get(square)
        out.append({
            "piece": piece(here),
            "attacks": [chess.square_name(target) for target in relations.attacked_squares(board, square)],
            "legal_moves": [move(board, legal) for legal in moves.sorted_legal_moves(board, square)],
            "attacked_by": [piece(relations.placed(board, attacker))
                            for attacker in relations.attackers(board, not here.color, square)],
            "defended_by": [piece(relations.placed(board, defender))
                            for defender in relations.attackers(board, here.color, square)],
            "pin": None if pin is None else {"pinner": piece(pin.slider), "shielded": piece(pin.behind),
                                             "absolute": pin.is_absolute_pin},
        })
    return out
