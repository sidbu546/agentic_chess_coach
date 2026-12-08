"""POST /v1/verify: check the coach's claims.

Rules-backed claims are decided here and now. Engine-backed claims use the same
search helpers as /v1/compare. With no engine they come back `unverifiable`
(a 200, never a 503).
"""
from __future__ import annotations

from collections.abc import Callable

import chess

from .. import SCHEMA_VERSION
from ..engine.pool import EnginePool
from ..engine.search import analyse, compare_at_root, line_for_move
from ..engine.types import EngineTimeout, EngineUnavailable
from ..rules import claims
from ..rules.board import is_legal, parse_uci
from ..rules.claims import ClaimCheck
from . import contract_v02 as wire
from .boards import board_from_ref
from .scoring import MATE_CP, mover_cp

ENGINE_BACKED = frozenset({"mate_in", "best_move", "better_than"})
TABLEBASE_BACKED = frozenset(
    {
        "tablebase_wdl",
        "outcome_preserving_move",
        "outcome_worsening_move",
        "tablebase_unique_winning_move",
    }
)


def _square(name: str) -> chess.Square:
    return chess.parse_square(name)


def _file(name: str) -> int:
    return chess.FILE_NAMES.index(name)


def _color(name: str | None) -> chess.Color | None:
    return None if name is None else wire.COLOR_BY_NAME[name]


def _pinned(board: chess.Board, claim: dict) -> ClaimCheck:
    """`pinned` means "v0.2 reports a PinFact for this square"."""
    square = _square(claim["square"])
    found = [pin for pin in wire.v02_pins(board) if pin.front.square == square]
    if "absolute" in claim:
        found = [pin for pin in found if pin.is_absolute_pin == claim["absolute"]]
    return ClaimCheck(bool(found), f"{claim['square']} is {'' if found else 'not '}pinned", tuple(found))


RULES_BACKED: dict[str, Callable[[chess.Board, dict], ClaimCheck]] = {
    "legal_move": lambda board, c: claims.legal_move(board, c["move"]),
    "legal_line": lambda board, c: claims.legal_line(board, c["moves"]),
    "piece_on": lambda board, c: claims.piece_on(
        board, _square(c["square"]), wire.PIECE_TYPE_BY_NAME[c["piece_type"]], _color(c["color"])),
    "attacks": lambda board, c: claims.attacks(board, _square(c["from"]), _square(c["to"])),
    "defends": lambda board, c: claims.defends(board, _square(c["from"]), _square(c["to"])),
    "pinned": _pinned,
    "hanging": lambda board, c: claims.hanging(board, _square(c["square"])),
    "in_check": lambda board, c: claims.in_check(board, _color(c["color"])),
    "material_balance": lambda board, c: claims.material_balance(board, c["balance_cp"]),
    "material_piece_delta": lambda board, c: claims.material_piece_delta(
        board, _color(c["color"]), wire.PIECE_TYPE_BY_NAME[c["piece_type"]], int(c["delta"])
    ),
    "open_file": lambda board, c: claims.open_file(board, _file(c["file"]), _color(c["open_for"])),
    "bishop_pair": lambda board, c: claims.bishop_pair(board, _color(c["color"])),
    "doubled_pawns": lambda board, c: claims.doubled_pawns(board, _color(c["color"]), _file(c["file"])),
    "isolated_pawn": lambda board, c: claims.isolated_pawn(board, _square(c["square"])),
    "passed_pawn": lambda board, c: claims.passed_pawn(board, _square(c["square"])),
}


def _verdict(ok: bool, reason: str, facts_=None) -> dict:
    out = {"verdict": "supported" if ok else "refuted", "reason": reason}
    if facts_:
        out["facts"] = facts_
    return out


def _score_after_or_mate(board: chess.Board, uci: str, restricted_line) -> int:
    """Mover-centric cp for a root move, matching the reference's mate-in-1 shortcut."""
    move = chess.Move.from_uci(uci)
    after = board.copy()
    after.push(move)
    if after.is_checkmate():
        return MATE_CP
    if restricted_line is None:
        return 0
    return mover_cp(restricted_line.score_white, board.turn == chess.WHITE)


def _engine_claim(board: chess.Board, claim: dict, pool: EnginePool, limits: dict | None) -> dict:
    kind = claim["type"]
    try:
        if kind == "mate_in":
            # Prefer a clear mate search; fall back to caller limits when provided.
            search_limits = limits or {"depth": 20}
            result = analyse(pool, board, search_limits, multipv=1)
            if not result.lines:
                return {"verdict": "unverifiable", "reason": "engine returned no lines"}
            score = result.lines[0].score_white
            want = 1 if claim["winner"] == "white" else -1
            ok = score["type"] == "mate" and score["value"] * want > 0 and abs(score["value"]) <= claim["moves"]
            return _verdict(ok, f"engine score: {score['type']} {score['value']}")

        moves = [claim["move"]] + ([claim["than"]] if kind == "better_than" else [])
        for uci in moves:
            if not is_legal(board, parse_uci(uci)):
                return _verdict(False, f"{uci} is not legal")

        if kind == "better_than":
            _, restricted = compare_at_root(pool, board, moves, limits)
            a = _score_after_or_mate(board, claim["move"], line_for_move(restricted, claim["move"]))
            b = _score_after_or_mate(board, claim["than"], line_for_move(restricted, claim["than"]))
            return _verdict(a > b, f"{claim['move']}: {a} cp, {claim['than']}: {b} cp (mover's view)")

        # best_move
        discovery, restricted = compare_at_root(pool, board, [claim["move"]], limits)
        if not discovery.lines:
            return {"verdict": "unverifiable", "reason": "engine returned no lines"}
        best_uci = discovery.lines[0].pv[0].uci()
        best_line = line_for_move(restricted, best_uci) or discovery.lines[0]
        best_cp = _score_after_or_mate(board, best_uci, best_line)
        mine = _score_after_or_mate(board, claim["move"], line_for_move(restricted, claim["move"]))
        tol = claim.get("tolerance_cp", 30)
        return _verdict(best_cp - mine <= tol,
                        f"best {best_cp} cp, {claim['move']} {mine} cp (mover's view)")
    except (EngineTimeout, EngineUnavailable) as exc:
        return {"verdict": "unverifiable", "reason": f"engine unavailable: {exc}"}


def _result(board: chess.Board, claim: dict, pool: EnginePool | None, limits: dict | None) -> dict:
    kind = claim["type"]
    if kind in ENGINE_BACKED:
        if pool is None or pool.degraded:
            return {"verdict": "unverifiable", "reason": "engine unavailable"}
        return _engine_claim(board, claim, pool, limits)
    if kind in TABLEBASE_BACKED:
        # Service-layer probe (local/remote); not rules and not Stockfish.
        from ..endgames.verify_claims import verify_tablebase_claim

        return verify_tablebase_claim(board, claim)
    check = RULES_BACKED.get(kind)
    if check is None:
        return {"verdict": "unverifiable", "reason": f"unknown claim type {kind}"}
    outcome = check(board, claim)
    result: dict = {"verdict": "supported" if outcome.holds else "refuted", "reason": outcome.reason}
    if outcome.evidence:
        result["facts"] = [wire.fact(relation) for relation in outcome.evidence]
    # Attach inventory provenance for material claims (Phase 6A).
    if kind in ("material_balance", "material_piece_delta"):
        from ..rules import material as material_rules

        result["material"] = {
            **material_rules.inventory_both(board),
            "summary": material_rules.imbalance_summary(board),
            "pure_pawn_imbalance": material_rules.pure_pawn_imbalance(board),
        }
    return result


def verify(request: dict, pool: EnginePool | None) -> dict:
    board = board_from_ref(request["position"])
    limits = request.get("limits")
    return {
        "schema_version": SCHEMA_VERSION,
        "results": [{"id": claim["id"], **_result(board, claim, pool, limits)} for claim in request["claims"]],
    }
