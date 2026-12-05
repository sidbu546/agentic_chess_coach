"""Conservative V1 concrete anchors for review_move (MATE / MATERIAL_LOSS / FORCED_DRAW)."""
from __future__ import annotations

from dataclasses import dataclass

import chess

from ..rules import material
from .policy import DELTA, MATE_CP, expected_score, score_to_mover_cp

# Minimum nominal material swing (centipawns) to call MATERIAL_LOSS.
MATERIAL_THRESHOLD = 100
# Max PV plies inspected for anchors (bounded trustworthy prefix).
MAX_ANCHOR_PLIES = 8


@dataclass(frozen=True)
class AnchorHit:
    kind: str
    at_ply: int
    summary: str


def _quiet(board: chess.Board) -> bool:
    return not board.is_check() and board.legal_moves  # not in check; material compare only when quiet


def find_anchor(
    root: chess.Board,
    reviewed_pv: list[chess.Move],
    best_score: dict,
    reviewed_score: dict,
) -> AnchorHit | None:
    """Inspect the reviewed PV for a V1-detectable concrete event.

    Does not invent positional stories. Returns None → GRADUAL.
    """
    if not reviewed_pv:
        return None
    mover_is_white = root.turn == chess.WHITE

    # Immediate mate / terminal after reviewed move.
    after = root.copy()
    after.push(reviewed_pv[0])
    if after.is_checkmate():
        # Reviewed move mates — that is not a "worse" anchor; caller shouldn't ask.
        return None
    if after.is_stalemate() or after.can_claim_draw():
        best_cp = score_to_mover_cp(best_score, mover_is_white)
        if expected_score(best_cp) - 0.5 >= DELTA:
            return AnchorHit(
                "FORCED_DRAW",
                1,
                "Reviewed move allows an immediate draw while the best line keeps a meaningful advantage.",
            )

    # Mate score against the mover on the reviewed line.
    if reviewed_score["type"] == "mate":
        mate_val = reviewed_score["value"]
        # White POV mate: negative mate means Black mates.
        mover_gets_mated = (mate_val < 0) if mover_is_white else (mate_val > 0)
        if mover_gets_mated:
            return AnchorHit(
                "MATE",
                max(1, abs(mate_val)),
                f"Reviewed line allows forced mate against the side to move (mate in {abs(mate_val)}).",
            )

    # Walk a bounded PV prefix for material loss vs root (quiet leaf).
    cursor = root.copy()
    root_mat = material.balance(root)
    for ply, move in enumerate(reviewed_pv[:MAX_ANCHOR_PLIES], start=1):
        if move not in cursor.legal_moves:
            break
        cursor.push(move)
        if cursor.is_checkmate():
            winner_white = cursor.turn != chess.WHITE  # side that just moved
            mover_lost = (not winner_white) if mover_is_white else winner_white
            if mover_lost:
                return AnchorHit("MATE", ply, f"Reviewed line ends in checkmate at ply {ply}.")
            return None
        if ply >= 2 and _quiet(cursor):
            swing = material.balance(cursor) - root_mat
            # From mover POV: white material up is +; if black to move, invert.
            mover_swing = swing if mover_is_white else -swing
            if mover_swing <= -MATERIAL_THRESHOLD:
                pawns = abs(mover_swing) / 100.0
                return AnchorHit(
                    "MATERIAL_LOSS",
                    ply,
                    f"Reviewed line loses about {pawns:.1f} pawns of material by ply {ply}.",
                )

    # Forced draw later in PV while best retains meaningful advantage.
    best_cp = score_to_mover_cp(best_score, mover_is_white)
    if expected_score(best_cp) - 0.5 >= DELTA:
        cursor = root.copy()
        for ply, move in enumerate(reviewed_pv[:MAX_ANCHOR_PLIES], start=1):
            if move not in cursor.legal_moves:
                break
            cursor.push(move)
            if cursor.is_stalemate() or cursor.is_insufficient_material() or cursor.can_claim_draw():
                return AnchorHit(
                    "FORCED_DRAW",
                    ply,
                    f"Reviewed line reaches a draw by ply {ply} while the best line stays meaningfully better.",
                )

    return None


def confirm_anchor_with_research(
    pool,
    root: chess.Board,
    reviewed_pv: list[chess.Move],
    hit: AnchorHit,
    limit,
) -> tuple[bool, object | None]:
    """If the anchor is deep in the PV, re-search the position just before it.

    Returns (confirmed, optional SearchResult for provenance).
    """
    from ..engine.search import _request  # internal helper
    from ..engine.types import SearchResult

    if hit.at_ply <= 2:
        return True, None
    # Re-search immediately before the event ply.
    before = root.copy()
    for move in reviewed_pv[: hit.at_ply - 1]:
        if move not in before.legal_moves:
            return False, None
        before.push(move)
    if before.is_game_over():
        return True, None
    result: SearchResult = pool.search(_request(before, limit, multipv=1))
    if not result.lines:
        return False, result
    score = result.lines[0].score_white
    mover_is_white = root.turn == chess.WHITE
    # Confirm mate still present / material still lost relative to root.
    if hit.kind == "MATE":
        if score["type"] == "mate":
            mate_val = score["value"]
            mover_gets_mated = (mate_val < 0) if mover_is_white else (mate_val > 0)
            return mover_gets_mated, result
        return False, result
    if hit.kind == "MATERIAL_LOSS":
        # After playing one more ply of the PV if available, check material.
        probe = before.copy()
        if hit.at_ply - 1 < len(reviewed_pv):
            mv = reviewed_pv[hit.at_ply - 1]
            if mv in probe.legal_moves:
                probe.push(mv)
        swing = material.balance(probe) - material.balance(root)
        mover_swing = swing if mover_is_white else -swing
        return mover_swing <= -MATERIAL_THRESHOLD, result
    if hit.kind == "FORCED_DRAW":
        return before.can_claim_draw() or before.is_stalemate() or before.is_insufficient_material(), result
    return False, result
