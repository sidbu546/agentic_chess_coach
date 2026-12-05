"""ThreatAnalysisSkill: bounded investigation of tactical threats and defenses.

Composes Core relations (hanging, pins, checks, attacks), material deltas, and
restricted Stockfish searches. Returns structured evidence — not coaching prose.

Operational definitions (skill-local):
- attack: geometric attacking relationship (may ignore pins for geometry).
- potential_threat: candidate move/idea needing investigation.
- concrete_threat: investigated candidate with a supported adverse consequence
  against examined defenses within budget.
- forcing_move: substantially constrains replies (checks/captures are candidates).
- forced_outcome: consequence established against examined alternatives (not PV-alone).
"""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any
from uuid import uuid4

import chess

from ..engine.budgets import THREAT_ANALYSIS_NODES, LimitSpec
from ..engine.pool import EnginePool
from ..engine.search import _request
from ..engine.types import EngineTimeout, EngineUnavailable, SearchResult
from ..errors import ContractError, engine_timeout, engine_unavailable
from ..handlers import contract_v02 as wire
from ..rules import material
from ..rules.board import is_legal, parse_uci
from ..rules.relations import alignments, hanging_pieces
from ..rules.status import game_status

# Frozen skill budget (server-owned); node limit lives in engine.budgets.
MAX_CANDIDATES = 5
MAX_DEFENSES = 4
MAX_ENGINE_CALLS = 8
BUDGET_NAME = "threat_analysis"

OBJECTIVES = frozenset(
    {
        "immediate_opportunities",  # threats STM can create now
        "opponent_pressure",  # pressure STM must address (hanging/in-check); no illegal pass
        "after_move",  # after a proposed legal move: what it threatens
        "investigate_candidate",  # investigate one supplied candidate
    }
)


@dataclass
class Budget:
    nodes: int = THREAT_ANALYSIS_NODES
    max_candidates: int = MAX_CANDIDATES
    max_defenses: int = MAX_DEFENSES
    max_engine_calls: int = MAX_ENGINE_CALLS
    engine_calls: int = 0
    nodes_used: int = 0
    exhausted: bool = False
    notes: list[str] = field(default_factory=list)

    def limit(self) -> LimitSpec:
        return LimitSpec(nodes=self.nodes, name=BUDGET_NAME)

    def charge(self, result: SearchResult) -> None:
        self.engine_calls += 1
        self.nodes_used += int(result.nodes or 0)
        if self.engine_calls >= self.max_engine_calls:
            self.exhausted = True
            self.notes.append("engine-call budget exhausted")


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


def _search(pool: EnginePool, board: chess.Board, budget: Budget, *, multipv: int = 1, root_moves=None) -> SearchResult | None:
    if budget.exhausted:
        return None
    try:
        result = pool.search(_request(board, budget.limit(), multipv=multipv, root_moves=root_moves))
    except EngineTimeout as exc:
        raise engine_timeout(str(exc)) from exc
    except EngineUnavailable as exc:
        raise engine_unavailable(str(exc)) from exc
    budget.charge(result)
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


def _candidate_moves(board: chess.Board) -> list[tuple[chess.Move, str, dict]]:
    """Bounded STM candidates: checks, hanging captures, loose captures, then quiet multipv later."""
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

    # Pin-aware: captures of absolutely/relatively pinned enemy pieces (alignment facts).
    for aln in alignments(board):
        if not aln.shields_own_piece:
            continue
        # Enemy piece on the pin line (front) is a capture target for the STM.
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


def _classify_severity(after: chess.Board, before: chess.Board, *, mate: bool, material_gain_cp: int, defended: bool) -> str:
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


def _investigate_candidate(
    board: chess.Board,
    move: chess.Move,
    kind: str,
    meta: dict,
    pool: EnginePool,
    budget: Budget,
    *,
    threat_id: str,
) -> dict[str, Any]:
    before_mat = material.balance(board)
    san_before = board.san(move)
    after = board.copy()
    after.push(move)
    after_mat = material.balance(after)
    # Gain from mover's perspective (White-minus-Black): if White moved, positive delta helps White.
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
    if not mate and not status.is_game_over and not budget.exhausted:
        # Opponent replies: prefer engine multipv among legal moves.
        result = _search(pool, after, budget, multipv=min(3, budget.max_defenses))
        reply_moves: list[chess.Move] = []
        if result and result.lines:
            for line in result.lines[: budget.max_defenses]:
                if line.pv:
                    reply_moves.append(line.pv[0])
        # Always include capturing the checking/capturing piece if legal.
        for m in after.legal_moves:
            if after.is_capture(m) and m.to_square == move.to_square:
                if m not in reply_moves:
                    reply_moves.insert(0, m)
        seen = set()
        for rm in reply_moves[: budget.max_defenses]:
            if rm.uci() in seen or not is_legal(after, rm):
                continue
            seen.add(rm.uci())
            b2 = after.copy()
            san = after.san(rm)
            b2.push(rm)
            bal2 = material.balance(b2)
            # Did the defense restore material / escape mate?
            gain_after_reply = (bal2 - before_mat) if board.turn == chess.WHITE else -(bal2 - before_mat)
            st2 = game_status(b2)
            viable = not st2.is_game_over or st2.state != "checkmate" or st2.winner == (not board.turn)
            # Viable if mover's net gain collapses near 0 or defender mates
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

    severity = _classify_severity(after, board, mate=mate, material_gain_cp=mover_gain, defended=best_defense_holds)
    supported = mate or (mover_gain >= 100 and not best_defense_holds)
    outcome = "supported" if supported else ("unresolved" if budget.exhausted else "refuted_or_defended")
    if severity == "no_concrete_threat_established":
        outcome = "no_concrete_threat"
    if severity == "defensible_threat":
        outcome = "defensible"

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
        "limitations": [
            "Defense list is bounded; unexamined legal replies may exist.",
            "Attacker/defender counts are not full static exchange evaluation.",
        ],
    }


def _opponent_pressure(board: chess.Board) -> list[dict]:
    """Pressure the side to move must consider — no hypothetical pass."""
    findings = []
    if board.is_check():
        findings.append(
            {
                "id": f"pressure-check-{uuid4().hex[:8]}",
                "kind": "in_check",
                "status": "concrete_threat",
                "severity": "immediate_check",
                "note": "Side to move is in check; replies are constrained to legal check evasions.",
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
                    "subsequent turn if it remains hanging after our move. This is not a hypothetical pass."
                ),
                "limitations": ["Whether every STM move leaves it hanging was not exhaustively checked here."],
            }
        )
    if not findings:
        findings.append(
            {
                "id": f"pressure-none-{uuid4().hex[:8]}",
                "kind": "none",
                "status": "no_concrete_threat_established",
                "severity": "no_concrete_threat_established",
                "note": "No check and no hanging own pieces detected by Core hanging rules.",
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
) -> dict:
    if objective not in OBJECTIVES:
        raise ContractError("invalid_request", f"unknown objective {objective!r}; choose from {sorted(OBJECTIVES)}")
    if board.is_game_over():
        raise ContractError("invalid_request", "Cannot analyze threats: the game is over.")

    budget = Budget()
    threats: list[dict] = []
    notes: list[str] = [
        "Checks/captures are candidate forcing moves, not automatic forced outcomes.",
        "Illustrative engine PVs are not treated as forced unless examined defenses support that claim.",
        "Hypothetical side-to-move pass is not used; opponent pressure uses hanging/in-check facts.",
    ]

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
        threats.append(
            _investigate_candidate(root, mv, "supplied_candidate", {}, pool, budget, threat_id=f"t-{uuid4().hex[:8]}")
        )
        return _response(board, objective, threats, budget, notes, prefix=prefix)

    # immediate_opportunities or after_move opportunities for the side to move in `root`
    cands = _candidate_moves(root)
    if focus_squares:
        focus = {chess.parse_square(s) for s in focus_squares if s}
        cands = [c for c in cands if c[0].from_square in focus or c[0].to_square in focus] + [
            c for c in cands if c[0].from_square not in focus and c[0].to_square not in focus
        ]

    # Optionally seed with engine top move if not already included and budget allows.
    if not budget.exhausted:
        discovery = _search(pool, root, budget, multipv=2)
        if discovery and discovery.lines:
            for line in discovery.lines[:2]:
                if not line.pv:
                    continue
                m0 = line.pv[0]
                if all(m0.uci() != c[0].uci() for c in cands):
                    kind = "engine_candidate"
                    meta = {}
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
        threats.append(
            _investigate_candidate(root, move, kind, meta, pool, budget, threat_id=f"t-{uuid4().hex[:8]}")
        )

    if not threats:
        threats.append(
            {
                "id": f"t-none-{uuid4().hex[:8]}",
                "status": "no_concrete_threat",
                "severity": "no_concrete_threat_established",
                "note": "No check/capture/hanging/loose candidates generated within skill rules.",
                "defenses_investigated": [],
            }
        )

    return _response(board, objective, threats, budget, notes, prefix=prefix)


def _response(
    board: chess.Board,
    objective: str,
    threats: list[dict],
    budget: Budget,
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
        "budget": {
            "name": BUDGET_NAME,
            "nodes_budget": budget.nodes,
            "nodes_used": budget.nodes_used,
            "engine_calls": budget.engine_calls,
            "max_engine_calls": budget.max_engine_calls,
            "max_candidates": budget.max_candidates,
            "max_defenses": budget.max_defenses,
            "exhausted": budget.exhausted,
            "notes": budget.notes,
        },
        "notes": notes,
        "semantics": {
            "attack": "Geometric or legal attacking relationship; not proof of material loss.",
            "potential_threat": "Candidate requiring investigation.",
            "concrete_threat": "Investigated opportunity with supported adverse consequence vs examined defenses.",
            "forcing_move": "Constrains replies (checks/captures are candidates, not automatic).",
            "forced_outcome": "Established against examined alternatives within budget — not a raw PV claim.",
            "hypothetical_pass": "Not used. Opponent pressure uses in-check and hanging-own-piece facts.",
        },
    }
