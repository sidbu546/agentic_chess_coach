"""Screen newly offered material using bounded legal target exchanges."""
from __future__ import annotations

from dataclasses import asdict
from typing import Any

import chess

from ..rules import material
from ..rules.exchange import ExchangeBudget, evaluate_exchange
from .methodology import (
    BRILLIANT_MAX_PRIOR_EXPECTED, BRILLIANT_MIN_AFTER_EXPECTED,
    BRILLIANT_MIN_MATERIAL_CP, expected_score, score_to_mover_cp,
)

MAX_TARGETS = 4


def screen_sacrifice(
    board_before: chess.Board, move: chess.Move, *,
    played_score: dict | None, best_score: dict | None, budget: ExchangeBudget | None = None,
) -> dict[str, Any]:
    mover = board_before.turn
    out = dict(candidate=False, eligible_brilliant_material=False, kind="non_sacrificial",
               material_delta_cp=0, hanging_after=False, effective_material_risk_cp=None,
               move=move.uci(), status="screened", reasons=[], exchanges=[])
    if not board_before.is_legal(move):
        out.update(status="unsupported", reasons=["illegal_move"])
        return out
    before = material.balance(board_before) * (1 if mover else -1)
    after = board_before.copy(stack=False)
    after.push(move)
    delta = material.balance(after) * (1 if mover else -1) - before
    out.update(before_balance_cp=before, material_delta_cp=delta,
               after_balance_cp=before + delta,
               hanging_after=after.is_attacked_by(after.turn, move.to_square))
    victim = board_before.piece_type_at(move.to_square)
    # Prefer the moved piece; also inspect exposed bystanders (e.g. a defender moved).
    targets = []
    for sq in chess.scan_forward(after.occupied_co[mover] & ~after.kings & ~after.pawns):
        if after.is_attacked_by(after.turn, sq):
            targets.append(sq)
    targets.sort(key=lambda sq: (sq != move.to_square, -material.NOMINAL_VALUE[after.piece_type_at(sq)], sq))
    unresolved = len(targets) > MAX_TARGETS
    if unresolved:
        out["reasons"].append("target_limit")
    risk = 0
    for sq in targets[:MAX_TARGETS]:
        local = evaluate_exchange(after, sq, budget=budget)
        entry = {"after": asdict(local)}
        out["exchanges"].append(entry)
        if local.balance_cp is None:
            unresolved = True
            continue
        loss = max(0, before - local.balance_cp)
        entry["net_concession_cp"] = loss
        risk = max(risk, loss)
        exchange = (sq == move.to_square and after.piece_type_at(sq) in (chess.ROOK, chess.QUEEN)
                    and victim in (chess.KNIGHT, chess.BISHOP))
        threshold = 200 if exchange else BRILLIANT_MIN_MATERIAL_CP
        if loss < threshold:
            continue

        # Static before/after exposure comparison, not a legal pass in a game line.
        origin = move.from_square if sq == move.to_square else sq
        if board_before.is_castling(move) and not board_before.piece_at(origin):
            unresolved = True
            entry["novelty"] = "unresolved_castling_rook"
            continue
        previous_loss = 0
        if board_before.is_attacked_by(not mover, origin):
            prior = board_before.copy(stack=False)
            prior.turn = not mover
            prior.ep_square = None
            if not prior.is_valid():
                unresolved = True
                entry["novelty"] = "unresolved_prior_turn"
                continue
            old = evaluate_exchange(prior, origin, budget=budget)
            entry["prior_static"] = asdict(old)
            if old.balance_cp is None:
                unresolved = True
                continue
            previous_loss = max(0, before - old.balance_cp)
        entry["additional_risk_cp"] = loss - previous_loss
        if loss - previous_loss < threshold:
            entry["novelty"] = "pre_existing_or_insufficient_increase"
            continue
        entry["novelty"] = "increased" if previous_loss else "new"
        out.update(candidate=True, eligible_brilliant_material=True,
                   kind="exchange_sacrifice" if exchange else "hanging_piece_sacrifice",
                   effective_material_risk_cp=loss, status="established_local",
                   target=chess.square_name(sq))
        out["reasons"].append("new_local_material_concession")
        break

    if not out["candidate"]:
        out.update(status="unresolved" if unresolved else "no_new_concession",
                   effective_material_risk_cp=None if unresolved else risk)
    for score, key in ((best_score, "prior_expected"), (played_score, "after_expected")):
        if score is not None:
            out[key] = expected_score(score_to_mover_cp(score, mover))
    if out.get("prior_expected", 0) >= BRILLIANT_MAX_PRIOR_EXPECTED:
        out["candidate"] = False
        out["reasons"].append("already_overwhelmingly_winning")
    if out.get("after_expected", 1) < BRILLIANT_MIN_AFTER_EXPECTED:
        out["candidate"] = False
        out["reasons"].append("resulting_position_not_viable")
    return out
