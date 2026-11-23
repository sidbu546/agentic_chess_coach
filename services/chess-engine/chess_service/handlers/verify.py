"""POST /v1/verify: check the coach's claims.

Rules-backed claims are decided here and now. Engine-backed claims need a search;
with no engine they come back `unverifiable` (a 200, never a 503), which the
contract defines for exactly this case.
"""
from __future__ import annotations

from collections.abc import Callable

import chess

from .. import SCHEMA_VERSION
from ..rules import claims
from ..rules.claims import ClaimCheck
from . import contract_v02 as wire
from .boards import board_from_ref

ENGINE_BACKED = frozenset({"mate_in", "best_move", "better_than"})


def _square(name: str) -> chess.Square:
    return chess.parse_square(name)


def _file(name: str) -> int:
    return chess.FILE_NAMES.index(name)


def _color(name: str | None) -> chess.Color | None:
    return None if name is None else wire.COLOR_BY_NAME[name]


def _pinned(board: chess.Board, claim: dict) -> ClaimCheck:
    """`pinned` means "v0.2 reports a PinFact for this square", so it is decided with
    the contract's pin selection rather than by the rules layer."""
    square = _square(claim["square"])
    found = [pin for pin in wire.v02_pins(board) if pin.front.square == square]
    if "absolute" in claim:
        found = [pin for pin in found if pin.is_absolute_pin == claim["absolute"]]
    return ClaimCheck(bool(found), f"{claim['square']} is {'' if found else 'not '}pinned", tuple(found))


# Contract claim type -> check. Each entry maps the claim's wire fields onto a rules check.
RULES_BACKED: dict[str, Callable[[chess.Board, dict], ClaimCheck]] = {
    "legal_move": lambda board, c: claims.legal_move(board, c["move"]),
    "legal_line": lambda board, c: claims.legal_line(board, c["moves"]),
    "piece_on": lambda board, c: claims.piece_on(board, _square(c["square"]),
                                                 wire.PIECE_TYPE_BY_NAME[c["piece_type"]], _color(c["color"])),
    "attacks": lambda board, c: claims.attacks(board, _square(c["from"]), _square(c["to"])),
    "defends": lambda board, c: claims.defends(board, _square(c["from"]), _square(c["to"])),
    "pinned": _pinned,
    "hanging": lambda board, c: claims.hanging(board, _square(c["square"])),
    "in_check": lambda board, c: claims.in_check(board, _color(c["color"])),
    "material_balance": lambda board, c: claims.material_balance(board, c["balance_cp"]),
    "open_file": lambda board, c: claims.open_file(board, _file(c["file"]), _color(c["open_for"])),
    "bishop_pair": lambda board, c: claims.bishop_pair(board, _color(c["color"])),
    "doubled_pawns": lambda board, c: claims.doubled_pawns(board, _color(c["color"]), _file(c["file"])),
    "isolated_pawn": lambda board, c: claims.isolated_pawn(board, _square(c["square"])),
    "passed_pawn": lambda board, c: claims.passed_pawn(board, _square(c["square"])),
}


def _result(board: chess.Board, claim: dict) -> dict:
    kind = claim["type"]
    if kind in ENGINE_BACKED:
        return {"verdict": "unverifiable", "reason": "engine unavailable"}
    check = RULES_BACKED.get(kind)
    if check is None:
        return {"verdict": "unverifiable", "reason": f"unknown claim type {kind}"}
    outcome = check(board, claim)
    result: dict = {"verdict": "supported" if outcome.holds else "refuted", "reason": outcome.reason}
    if outcome.evidence:
        result["facts"] = [wire.fact(relation) for relation in outcome.evidence]
    return result


def verify(request: dict) -> dict:
    board = board_from_ref(request["position"])
    return {"schema_version": SCHEMA_VERSION,
            "results": [{"id": claim["id"], **_result(board, claim)} for claim in request["claims"]]}
