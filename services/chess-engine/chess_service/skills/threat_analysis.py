"""ThreatAnalysisSkill: bounded investigation of tactical threats and defenses.

Composes Core relations (hanging, pins, checks, attacks), material deltas, and
restricted Stockfish searches. Returns structured evidence — not coaching prose.

Operational definitions (skill-local):
- attack: geometric attacking relationship (may ignore pins for geometry).
- potential_threat: candidate move/idea needing investigation.
- concrete_threat: investigated candidate with a supported adverse consequence
  against *sampled* defenses within budget (not exhaustively forced).
- forcing_move: substantially constrains replies (checks/captures are candidates).
- consequence_vs_sampled_defenses: outcome established against examined replies only.
"""
from __future__ import annotations

from typing import Any
from uuid import uuid4

import chess

from ..engine.budgets import THREAT_ANALYSIS_NODES
from ..engine.pool import EnginePool
from ..engine.search import _request
from ..engine.types import EngineTimeout, EngineUnavailable, SearchResult
from ..errors import ContractError, engine_timeout, engine_unavailable
from ..handlers import contract_v02 as wire
from ..rules import material
from ..rules.board import is_legal, parse_uci
from ..rules.relations import alignments, hanging_pieces
from ..rules.status import game_status
from .shared_budget import SharedBudget

MAX_CANDIDATES = 5
MAX_DEFENSES = 4
MAX_ENGINE_CALLS = 8
BUDGET_NAME = "threat_analysis"

OBJECTIVES = frozenset(
    {
        "immediate_opportunities",
        "opponent_pressure",
        "after_move",
        "investigate_candidate",
    }
)

CONSEQUENCE_KINDS = frozenset(
    {
        "legal_illustrative_continuation",
        "engine_supported_consequence",
        "consequence_vs_sampled_defenses",
        "exhaustively_established_consequence",  # reserved; skill does not claim this under bounded budgets
        "unresolved_outcome",
    }
)


def _new_budget() -> SharedBudget:
    return SharedBudget(
        name=BUDGET_NAME,
        nodes=THREAT_ANALYSIS_NODES,
        max_engine_calls=MAX_ENGINE_CALLS,
        max_candidates=MAX_CANDIDATES,
        max_defenses=MAX_DEFENSES,
    )


def _move_obj(board: chess.Board, move: chess.Move) -> dict:
    return {"uci": move.uci(), "san": board.san(move)}


def _piece_wire(board: chess.Board, square: chess.Square) -> dict | None:
    p = board.piece_at(square)
    if p is None:
        return None
    return {"square": chess.square_name(square), "type": chess.piece_name(p.piece_type), "color": "white" if p.color else "black"}


def _material_snapshot(board: chess.Board) -> dict:
    return {
        **material.inventory_both(board),
        "summary": material.imbalance_summary(board),
        "pure_pawn_imbalance": material.pure_pawn_imbalance(board),
    }


def _search(
    pool: EnginePool,
    board: chess.Board,
    budget: SharedBudget,
    *,
    multipv: int = 1,
    root_moves=None,
    role: str = "threat_search",
) -> SearchResult | None:
    if budget.exhausted:
        return None
    try:
        result = pool.search(_request(board, budget.limit(), multipv=multipv, root_moves=root_moves))
    except EngineTimeout as exc:
        raise engine_timeout(str(exc)) from exc
    except EngineUnavailable as exc:
        raise engine_unavailable(str(exc)) from exc
    roots = list(root_moves) if root_moves is not None else None
    budget.charge(result, role=role, multipv=multipv, root_moves=roots)
    return result


def _loose_enemy_targets(board: chess.Board) -> list[chess.Square]:
    """Enemy pieces with more attackers than defenders (simple count; not full SEE)."""
    out = []
    enemy = not board.turn
    for sq in chess.SQUARES:
        p = board.piece_at(sq)
        if p is None or p.color != enemy or p.piece_type == chess.KING:
            continue
        attackers = board.attackers(board.turn, sq)
        defenders = board.attackers(enemy, sq)
        if attackers and len(attackers) > len(defenders):
            out.append(sq)
    return out


def candidate_threat_moves(board: chess.Board) -> list[tuple[chess.Move, str, dict]]:
    """Public helper for composition: bounded STM threat candidates."""
    cands: list[tuple[chess.Move, str, dict]] = []
    seen: set[str] = set()

    def add(move: chess.Move, kind: str, meta: dict) -> None:
        u = move.uci()
        if u in seen or not is_legal(board, move):
            return
        seen.add(u)
        cands.append((move, kind, meta))

    hanging = {h.piece.square for h in hanging_pieces(board) if h.piece.color != board.turn}
    loose = set(_loose_enemy_targets(board))

    for move in board.legal_moves:
        if board.gives_check(move):
            add(move, "check", {"gives_check": True})
        if board.is_capture(move) and move.to_square in hanging:
            add(move, "capture_hanging", {"target": _piece_wire(board, move.to_square)})
        elif board.is_capture(move) and move.to_square in loose:
            add(move, "capture_loose", {"target": _piece_wire(board, move.to_square)})

    for aln in alignments(board):
        if not aln.shields_own_piece:
            continue
        if aln.front.color == board.turn:
            continue
        for move in board.legal_moves:
            if move.to_square == aln.front.square and board.is_capture(move):
                add(
                    move,
                    "capture_pinned",
                    {
                        "target": _piece_wire(board, aln.front.square),
                        "absolute": aln.is_absolute_pin,
                    },
                )
    return cands


def _classify_severity(*, mate: bool, material_gain_cp: int, defended: bool) -> str:
    if mate:
        return "immediate_mate_threat"
    if material_gain_cp >= 300 and not defended:
        return "concrete_material_loss_threat"
    if material_gain_cp >= 100:
        return "significant_tactical_opportunity"
    if defended and material_gain_cp > 0:
        return "defensible_threat"
    if material_gain_cp <= 0 and not mate:
        return "no_concrete_threat_established"
    return "potential_unconfirmed"


def investigate_threat_candidate(
    board: chess.Board,
    move: chess.Move,
    kind: str,
    meta: dict,
    pool: EnginePool,
    budget: SharedBudget,
    *,
    threat_id: str | None = None,
) -> dict[str, Any]:
    """Investigate one candidate; charges `budget` (shared-safe)."""
    threat_id = threat_id or f"t-{uuid4().hex[:8]}"
    before_mat = material.balance(board)
    san_before = board.san(move)
    after = board.copy()
    after.push(move)
    after_mat = material.balance(after)
    raw_delta = after_mat - before_mat
    mover_gain = raw_delta if board.turn == chess.WHITE else -raw_delta
    status = game_status(after)
    mate = status.state == "checkmate"
    relationships = []
    if meta.get("target"):
        relationships.append({"kind": "target", **meta["target"]})
    if after.is_check():
        relationships.append({"kind": "check", "side_in_check": "white" if after.turn == chess.WHITE else "black"})

    defenses: list[dict] = []
    best_defense_holds = False
    search_ids: list[str] = []
    if not mate and not status.is_game_over and not budget.exhausted:
        result = _search(pool, after, budget, multipv=min(3, budget.max_defenses), role="defense_multipv")
        reply_moves: list[chess.Move] = []
        if result and result.lines:
            search_ids.append(result.id)
            for line in result.lines[: budget.max_defenses]:
                if line.pv:
                    reply_moves.append(line.pv[0])
        for m in after.legal_moves:
            if after.is_capture(m) and m.to_square == move.to_square and m not in reply_moves:
                reply_moves.insert(0, m)
        seen: set[str] = set()
        for rm in reply_moves[: budget.max_defenses]:
            if rm.uci() in seen or not is_legal(after, rm):
                continue
            seen.add(rm.uci())
            b2 = after.copy()
            san = after.san(rm)
            b2.push(rm)
            bal2 = material.balance(b2)
            gain_after_reply = (bal2 - before_mat) if board.turn == chess.WHITE else -(bal2 - before_mat)
            st2 = game_status(b2)
            holds = gain_after_reply <= 50 and not mate
            if st2.state == "checkmate" and st2.winner != board.turn:
                holds = True
            if holds:
                best_defense_holds = True
            defenses.append(
                {
                    "move": {"uci": rm.uci(), "san": san},
                    "classification": "viable_defense" if holds else "examined_reply",
                    "material_after": _material_snapshot(b2),
                    "mover_net_cp_vs_root": gain_after_reply,
                    "status": st2.state,
                }
            )

    severity = _classify_severity(mate=mate, material_gain_cp=mover_gain, defended=best_defense_holds)
    supported = mate or (mover_gain >= 100 and not best_defense_holds)
    if severity == "no_concrete_threat_established":
        outcome = "no_concrete_threat"
        consequence_kind = "unresolved_outcome"
    elif severity == "defensible_threat":
        outcome = "defensible"
        consequence_kind = "consequence_vs_sampled_defenses"
    elif supported:
        outcome = "supported_vs_sampled_defenses"
        consequence_kind = "mate" if mate else "consequence_vs_sampled_defenses"
    elif budget.exhausted:
        outcome = "unresolved"
        consequence_kind = "unresolved_outcome"
    else:
        outcome = "refuted_or_defended"
        consequence_kind = "consequence_vs_sampled_defenses"

    return {
        "id": threat_id,
        "candidate": {"uci": move.uci(), "san": san_before},
        "candidate_kind": kind,
        "threatening_side": "white" if board.turn == chess.WHITE else "black",
        "target": meta.get("target"),
        "relationships": relationships,
        "continuation": [_move_obj(board, move)],
        "material_before": _material_snapshot(board),
        "material_after": _material_snapshot(after),
        "mover_material_gain_cp": mover_gain,
        "mate": mate,
        "mate_winner": None if not mate else ("white" if status.winner == chess.WHITE else "black"),
        "defenses_investigated": defenses,
        "defense_scope": f"examined up to {len(defenses)} replies; not exhaustive",
        "severity": severity,
        "status": outcome,
        "consequence_kind": consequence_kind,
        "forcedness_claim": "none",
        "search_ids": search_ids,
        "limitations": [
            "Defense list is bounded; unexamined legal replies may exist.",
            "Attacker/defender counts are not full static exchange evaluation.",
            "Supported status means consequence held against sampled defenses, not mathematical force.",
        ],
    }


def _opponent_pressure(board: chess.Board) -> list[dict]:
    """Direct board pressure only: in-check and hanging own pieces. Not exhaustive opponent threats."""
    findings = []
    if board.is_check():
        findings.append(
            {
                "id": f"pressure-check-{uuid4().hex[:8]}",
                "kind": "in_check",
                "status": "direct_board_pressure",
                "severity": "immediate_check",
                "note": (
                    "Side to move is in check; replies are constrained to legal check evasions. "
                    "This is direct board pressure, not a complete opponent-threat catalogue."
                ),
                "hanging": [],
            }
        )
    hanging = [h for h in hanging_pieces(board) if h.piece.color == board.turn]
    for h in hanging:
        findings.append(
            {
                "id": f"pressure-hang-{chess.square_name(h.piece.square)}",
                "kind": "own_piece_hanging",
                "status": "potential_threat",
                "severity": "concrete_material_loss_threat",
                "target": _piece_wire(board, h.piece.square),
                "attackers": [
                    {"square": chess.square_name(a.square), "type": chess.piece_name(a.piece_type)} for a in h.attackers
                ],
                "note": (
                    "Own piece is currently hanging (attacked, not defended). Opponent may capture it on a "
                    "subsequent turn if it remains hanging after our move. Not a hypothetical pass; not proof "
                    "of a verified tactical intention beyond the hanging fact."
                ),
                "limitations": [
                    "opponent_pressure is limited to checks and hanging own pieces — not exhaustive threat detection.",
                    "Whether every STM move leaves it hanging was not exhaustively checked here.",
                ],
            }
        )
    if not findings:
        findings.append(
            {
                "id": f"pressure-none-{uuid4().hex[:8]}",
                "kind": "none",
                "status": "no_concrete_threat_established",
                "severity": "no_concrete_threat_established",
                "note": (
                    "No check and no hanging own pieces under Core hanging rules. "
                    "Quiet tactical threats are out of scope for opponent_pressure."
                ),
            }
        )
    return findings


def analyze_threats(
    board: chess.Board,
    pool: EnginePool,
    *,
    objective: str = "immediate_opportunities",
    proposed_move: str | None = None,
    candidate_move: str | None = None,
    focus_squares: list[str] | None = None,
    budget: SharedBudget | None = None,
) -> dict:
    if objective not in OBJECTIVES:
        raise ContractError("invalid_request", f"unknown objective {objective!r}; choose from {sorted(OBJECTIVES)}")
    if board.is_game_over():
        raise ContractError("invalid_request", "Cannot analyze threats: the game is over.")

    own_budget = budget is None
    budget = budget or _new_budget()
    threats: list[dict] = []
    notes: list[str] = [
        "Checks/captures are candidate forcing moves, not automatic forced outcomes.",
        "Illustrative engine PVs are not treated as forced; consequences are vs sampled defenses.",
        "Hypothetical side-to-move pass is not used; opponent_pressure is checks + hanging own pieces only.",
        "supported_vs_sampled_defenses ≠ exhaustively forced.",
    ]
    if not own_budget:
        notes.append("Using shared/composed investigation budget.")

    root = board
    prefix: list[dict] = []
    if objective == "after_move":
        if not proposed_move:
            raise ContractError("invalid_request", "after_move requires proposed_move (UCI)")
        mv = parse_uci(proposed_move)
        if not is_legal(board, mv):
            raise ContractError("invalid_request", f"{proposed_move} is not legal here")
        prefix = [_move_obj(board, mv)]
        root = board.copy()
        root.push(mv)
        notes.append("Analysis is after the proposed legal move; that position is reachable.")

    if objective == "opponent_pressure":
        threats = _opponent_pressure(root)
        return _response(board, objective, threats, budget, notes, prefix=prefix)

    if objective == "investigate_candidate":
        if not candidate_move:
            raise ContractError("invalid_request", "investigate_candidate requires candidate_move (UCI)")
        mv = parse_uci(candidate_move)
        if not is_legal(root, mv):
            raise ContractError("invalid_request", f"{candidate_move} is not legal in the analysis position")
        threats.append(investigate_threat_candidate(root, mv, "supplied_candidate", {}, pool, budget))
        return _response(board, objective, threats, budget, notes, prefix=prefix)

    cands = candidate_threat_moves(root)
    if focus_squares:
        focus = {chess.parse_square(s) for s in focus_squares if s}
        cands = [c for c in cands if c[0].from_square in focus or c[0].to_square in focus] + [
            c for c in cands if c[0].from_square not in focus and c[0].to_square not in focus
        ]

    if not budget.exhausted:
        discovery = _search(pool, root, budget, multipv=2, role="discovery")
        if discovery and discovery.lines:
            for line in discovery.lines[:2]:
                if not line.pv:
                    continue
                m0 = line.pv[0]
                if all(m0.uci() != c[0].uci() for c in cands):
                    kind = "engine_candidate"
                    meta: dict = {}
                    if root.gives_check(m0):
                        kind = "check"
                    elif root.is_capture(m0):
                        kind = "capture"
                        meta = {"target": _piece_wire(root, m0.to_square)}
                    cands.append((m0, kind, meta))

    selected = cands[: budget.max_candidates]
    if len(cands) > len(selected):
        notes.append(f"Candidate set truncated to {budget.max_candidates} of {len(cands)} generated candidates.")

    for move, kind, meta in selected:
        if budget.exhausted:
            notes.append("Stopped candidate investigation: budget exhausted.")
            break
        threats.append(investigate_threat_candidate(root, move, kind, meta, pool, budget))

    if not threats:
        threats.append(
            {
                "id": f"t-none-{uuid4().hex[:8]}",
                "status": "no_concrete_threat",
                "severity": "no_concrete_threat_established",
                "consequence_kind": "unresolved_outcome",
                "forcedness_claim": "none",
                "note": "No check/capture/hanging/loose candidates generated within skill rules.",
                "defenses_investigated": [],
            }
        )

    return _response(board, objective, threats, budget, notes, prefix=prefix)


def _response(
    board: chess.Board,
    objective: str,
    threats: list[dict],
    budget: SharedBudget,
    notes: list[str],
    *,
    prefix: list[dict],
) -> dict:
    return {
        "objective": objective,
        "position": wire.position(board),
        "status": wire.status(game_status(board)),
        "analysis_position_prefix": prefix,
        "threats": threats,
        "budget": budget.as_wire(),
        "searches": list(budget.searches),
        "notes": notes,
        "semantics": {
            "attack": "Geometric or legal attacking relationship; not proof of material loss.",
            "potential_threat": "Candidate requiring investigation.",
            "concrete_threat": "Opportunity with adverse consequence against sampled defenses (not exhaustive force).",
            "forcing_move": "Constrains replies (checks/captures are candidates, not automatic).",
            "consequence_vs_sampled_defenses": "Held against examined replies within budget — not mathematically forced.",
            "exhaustively_established_consequence": "Not claimed by this skill under bounded budgets.",
            "hypothetical_pass": "Not used. opponent_pressure = in-check + hanging own pieces only.",
            "opponent_pressure_scope": "Not exhaustive opponent-threat detection.",
        },
    }
