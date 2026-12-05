"""TacticalMechanismAnalysis: why tactical ideas work (Phase 6D.2).

Composes Core relationship/mobility facts, relationship diffs, and Threat Analysis
investigation helpers under a shared budget. Returns structured mechanism evidence —
not coaching prose. Does not claim exhaustively forced outcomes.
"""
from __future__ import annotations

from typing import Any
from uuid import uuid4

import chess

from ..engine.budgets import TACTICAL_MECHANISM_NODES
from ..engine.pool import EnginePool
from ..engine.search import _request
from ..engine.types import EngineTimeout, EngineUnavailable
from ..errors import ContractError, engine_timeout, engine_unavailable
from ..handlers import contract_v02 as wire
from ..rules.board import is_legal, parse_uci
from ..rules.mobility import legal_moves_from, mobility_wire, piece_mobility
from ..rules.relationship_diff import relationship_diff
from ..rules.relations import alignments, hanging_pieces
from ..rules.status import game_status
from .shared_budget import SharedBudget
from .threat_analysis import investigate_threat_candidate

# Server-owned composed budget (covers nested threat investigations).
MAX_ENGINE_CALLS = 10
MAX_CANDIDATES = 4
MAX_DEFENSES = 4
MAX_HYPOTHESES = 4
BUDGET_NAME = "tactical_mechanism"

OBJECTIVES = frozenset(
    {
        "explain_move",
        "investigate_hypothesis",
        "identify_mechanisms",
        "contrast_moves",
        "investigate_trapped",
    }
)

MECHANISM_KINDS = frozenset(
    {
        "hanging_capture",
        "pin_exploitation",
        "fork",
        "clearance_discovery",
        "restricted_mobility",
        "overload_experimental",
    }
)

EVIDENCE_LEVELS = (
    "geometric_detected",
    "legal_established",
    "hypothesis_proposed",
    "continuation_observed",
    "consequence_vs_sampled",
    "mechanism_supported_in_scope",
    "refuted",
    "unresolved",
)


def _budget() -> SharedBudget:
    return SharedBudget(
        name=BUDGET_NAME,
        nodes=TACTICAL_MECHANISM_NODES,
        max_engine_calls=MAX_ENGINE_CALLS,
        max_candidates=MAX_CANDIDATES,
        max_defenses=MAX_DEFENSES,
        max_hypotheses=MAX_HYPOTHESES,
    )


def _search(pool: EnginePool, board: chess.Board, budget: SharedBudget, *, multipv: int = 1, role: str = "mech_search"):
    if budget.exhausted:
        return None
    try:
        result = pool.search(_request(board, budget.limit(), multipv=multipv))
    except EngineTimeout as exc:
        raise engine_timeout(str(exc)) from exc
    except EngineUnavailable as exc:
        raise engine_unavailable(str(exc)) from exc
    budget.charge(result, role=role, multipv=multipv)
    return result


def _move_obj(board: chess.Board, move: chess.Move) -> dict:
    return {"uci": move.uci(), "san": board.san(move)}


def _piece_wire(board: chess.Board, square: chess.Square) -> dict | None:
    p = board.piece_at(square)
    if p is None:
        return None
    return {
        "square": chess.square_name(square),
        "type": chess.piece_name(p.piece_type),
        "color": "white" if p.color else "black",
    }


def _mech(
    *,
    kind: str,
    evidence_level: str,
    hypothesis: str,
    relationships: list[dict],
    candidate: dict | None = None,
    threat: dict | None = None,
    diff: dict | None = None,
    note: str = "",
    limitations: list[str] | None = None,
    contrast: dict | None = None,
) -> dict[str, Any]:
    return {
        "id": f"m-{uuid4().hex[:8]}",
        "kind": kind,
        "evidence_level": evidence_level,
        "hypothesis": hypothesis,
        "candidate": candidate,
        "relationships": relationships,
        "threat_evidence": threat,
        "relationship_diff": diff,
        "contrast": contrast,
        "note": note,
        "limitations": limitations
        or [
            "Mechanism support is within investigated scope and sampled defenses.",
            "Not mathematically forced unless explicitly exhaustively established (this skill does not claim that).",
        ],
        "forcedness_claim": "none",
    }


def _hanging_capture_mech(board: chess.Board, move: chess.Move, pool: EnginePool, budget: SharedBudget) -> dict | None:
    if not board.is_capture(move):
        return None
    target = board.piece_at(move.to_square)
    if target is None:
        return None
    hanging = {h.piece.square for h in hanging_pieces(board) if h.piece.color != board.turn}
    is_hang = move.to_square in hanging
    rel = [{"kind": "capture_target", **(_piece_wire(board, move.to_square) or {})}]
    if is_hang:
        rel.append({"kind": "hanging", "square": chess.square_name(move.to_square)})
    threat = investigate_threat_candidate(
        board, move, "capture_hanging" if is_hang else "capture", {"target": _piece_wire(board, move.to_square)}, pool, budget
    )
    level = "hypothesis_proposed"
    if threat.get("status") == "supported_vs_sampled_defenses":
        level = "mechanism_supported_in_scope" if is_hang else "consequence_vs_sampled"
    elif threat.get("status") in ("defensible", "refuted_or_defended"):
        level = "refuted"
    elif threat.get("status") == "unresolved":
        level = "unresolved"
    else:
        level = "continuation_observed"
    return _mech(
        kind="hanging_capture",
        evidence_level=level,
        hypothesis="Capture hanging/undefended piece" if is_hang else "Capture that may win material after defenses",
        relationships=rel,
        candidate=_move_obj(board, move),
        threat=threat,
        note="Attacker/defender counts alone do not prove a win; threat investigation supplies sampled defense outcomes.",
    )


def _pin_mech(board: chess.Board, move: chess.Move, pool: EnginePool, budget: SharedBudget) -> dict | None:
    # Relevant if capturing a pinned piece or adding pressure along a pin line.
    pin_hits = []
    for aln in alignments(board):
        if not aln.shields_own_piece:
            continue
        if move.to_square == aln.front.square or (
            move.from_square != aln.slider.square
            and chess.square_name(move.to_square) in {chess.square_name(s) for s in aln.squares}
        ):
            pin_hits.append(aln)
    if not pin_hits and not (
        board.is_capture(move)
        and any(aln.front.square == move.to_square and aln.shields_own_piece for aln in alignments(board))
    ):
        # After-move: did we create a new pin? Check via diff later; skip if no pre-move pin link.
        return None
    if not pin_hits:
        for aln in alignments(board):
            if aln.shields_own_piece and aln.front.square == move.to_square:
                pin_hits.append(aln)
    if not pin_hits:
        return None
    aln = pin_hits[0]
    rel = [
        {
            "kind": "pin",
            "absolute": aln.is_absolute_pin,
            "slider": chess.square_name(aln.slider.square),
            "front": chess.square_name(aln.front.square),
            "behind": chess.square_name(aln.behind.square),
        }
    ]
    threat = None
    if board.is_capture(move) and not budget.exhausted:
        threat = investigate_threat_candidate(
            board,
            move,
            "capture_pinned",
            {"target": _piece_wire(board, move.to_square), "absolute": aln.is_absolute_pin},
            pool,
            budget,
        )
    after = board.copy()
    after.push(move)
    diff = relationship_diff(board, after, focus={aln.front.square, move.to_square, move.from_square})
    level = "legal_established"
    if threat and threat.get("status") == "supported_vs_sampled_defenses":
        level = "mechanism_supported_in_scope"
    elif threat and threat.get("status") in ("defensible", "refuted_or_defended"):
        level = "refuted"
    elif aln.is_absolute_pin:
        level = "hypothesis_proposed"
    return _mech(
        kind="pin_exploitation",
        evidence_level=level,
        hypothesis=(
            "Exploit absolute pin"
            if aln.is_absolute_pin
            else "Pressure relative alignment (not proven material loss from alignment alone)"
        ),
        relationships=rel,
        candidate=_move_obj(board, move),
        threat=threat,
        diff=diff,
        note="Relative pins are alignments with value ordering, not automatic material wins.",
    )


def _fork_mech(board: chess.Board, move: chess.Move, pool: EnginePool, budget: SharedBudget) -> dict | None:
    after = board.copy()
    after.push(move)
    mover = after.piece_at(move.to_square)
    if mover is None:
        return None
    targets = []
    for sq in after.attacks(move.to_square):
        p = after.piece_at(sq)
        if p is None or p.color == mover.color:
            continue
        # King or hanging/loose-ish enemy piece
        hang = {h.piece.square for h in hanging_pieces(after) if h.piece.color != mover.color}
        valuable = p.piece_type in (chess.KING, chess.QUEEN, chess.ROOK, chess.BISHOP, chess.KNIGHT)
        if p.piece_type == chess.KING or sq in hang or valuable:
            targets.append(_piece_wire(after, sq))
    if len(targets) < 2:
        return None
    # Was this already a double attack from from_square before?
    before_targets = []
    for sq in board.attacks(move.from_square):
        p = board.piece_at(sq)
        if p and p.color != board.turn:
            before_targets.append(chess.square_name(sq))
    newly = len(before_targets) < 2
    rel = [{"kind": "fork_targets", "targets": targets, "newly_created": newly}]
    threat = None
    if not budget.exhausted:
        threat = investigate_threat_candidate(board, move, "fork_candidate", {}, pool, budget)
    level = "geometric_detected"
    if threat and threat.get("status") == "supported_vs_sampled_defenses":
        level = "mechanism_supported_in_scope"
    elif threat and threat.get("status") in ("defensible", "refuted_or_defended"):
        level = "refuted"
    else:
        level = "hypothesis_proposed"
    return _mech(
        kind="fork",
        evidence_level=level,
        hypothesis="Double attack / fork against multiple vulnerable targets",
        relationships=rel,
        candidate=_move_obj(board, move),
        threat=threat,
        note="A geometric fork is not automatically a winning tactical fork.",
        diff=relationship_diff(board, after, focus={move.to_square}),
    )


def _clearance_discovery_mech(board: chess.Board, move: chess.Move, pool: EnginePool, budget: SharedBudget) -> dict | None:
    after = board.copy()
    after.push(move)
    diff = relationship_diff(board, after, focus={move.from_square, move.to_square})
    # Discovery/clearance signal: new checks, new hanging, or opened attacks by another slider through vacated square.
    discovered_check = after.is_check() and not board.gives_check(move)
    # Vacated square enables a friendly slider attack that didn't exist geometrically from that piece before.
    vacated = move.from_square
    new_slider_hits = []
    for aln in alignments(after):
        if vacated in aln.squares and aln.slider.color == (not after.turn):  # mover's color
            new_slider_hits.append(
                {
                    "slider": chess.square_name(aln.slider.square),
                    "front": chess.square_name(aln.front.square),
                    "behind": chess.square_name(aln.behind.square),
                }
            )
    if not discovered_check and not diff.get("new_hanging") and not new_slider_hits and not diff.get("opened_attacks_by_moved_piece"):
        return None
    threat = None
    if not budget.exhausted and (discovered_check or diff.get("new_hanging")):
        threat = investigate_threat_candidate(board, move, "clearance_or_discovery", {}, pool, budget)
    level = "continuation_observed"
    if threat and threat.get("status") == "supported_vs_sampled_defenses":
        level = "mechanism_supported_in_scope"
    elif threat and threat.get("status") in ("defensible", "refuted_or_defended"):
        level = "refuted"
    elif discovered_check or new_slider_hits:
        level = "hypothesis_proposed"
    return _mech(
        kind="clearance_discovery",
        evidence_level=level,
        hypothesis="Clearance / discovered attack / opened line after the candidate move",
        relationships=[
            {"kind": "discovered_check", "value": discovered_check},
            {"kind": "alignments_through_vacated", "value": new_slider_hits[:4]},
        ],
        candidate=_move_obj(board, move),
        threat=threat,
        diff=diff,
        note="Opened lines are not automatically tactically decisive.",
    )


def _trapped_investigation(board: chess.Board, square: chess.Square, pool: EnginePool, budget: SharedBudget) -> dict:
    piece = board.piece_at(square)
    if piece is None:
        raise ContractError("invalid_request", f"No piece on {chess.square_name(square)}")
    mob = piece_mobility(board, square)
    assert mob is not None
    escapes = legal_moves_from(board, square)
    hang = any(h.piece.square == square for h in hanging_pieces(board))
    attackers = [
        {"square": chess.square_name(s), "type": chess.piece_name(board.piece_at(s).piece_type)}
        for s in board.attackers(not piece.color, square)
        if board.piece_at(s)
    ]
    defenders = [
        {"square": chess.square_name(s), "type": chess.piece_name(board.piece_at(s).piece_type)}
        for s in board.attackers(piece.color, square)
        if board.piece_at(s)
    ]
    # Other-piece defenses: captures of attackers, interpositions not fully enumerated —
    # sample legal moves that capture an attacker or add a defender by capture-recapture path via threat.
    other_resources: list[dict] = []
    for m in list(board.legal_moves)[:40]:
        if m.from_square == square:
            continue
        if board.is_capture(m) and m.to_square in {chess.parse_square(a["square"]) for a in attackers}:
            other_resources.append({"kind": "capture_attacker", "move": _move_obj(board, m)})
        if len(other_resources) >= 4:
            break

    threat = None
    # If STM is the attacker of this piece, investigate capturing it.
    capture = None
    if piece.color != board.turn:
        for m in board.legal_moves:
            if m.to_square == square and board.is_capture(m):
                capture = m
                break
        if capture and not budget.exhausted:
            threat = investigate_threat_candidate(
                board, capture, "capture_restricted", {"target": _piece_wire(board, square)}, pool, budget
            )

    classification = "low_legal_mobility" if mob.legal_moves <= 2 else "restricted_but_mobile"
    if mob.legal_moves == 0 and hang:
        classification = "cannot_move_and_hanging"
    elif mob.legal_moves == 0 and defenders:
        classification = "cannot_move_but_defended"
    elif mob.legal_moves > 0 and hang:
        classification = "attacked_with_escape_options"

    level = "legal_established"
    if threat and threat.get("status") == "supported_vs_sampled_defenses" and classification in (
        "cannot_move_and_hanging",
        "attacked_with_escape_options",
    ):
        # Only claim trapping-in-scope if escapes don't save material in sampled sense —
        # if escapes exist, qualify.
        if mob.legal_moves == 0:
            level = "mechanism_supported_in_scope"
            classification = "apparently_trapped_in_scope"
        else:
            level = "hypothesis_proposed"
            classification = "restricted_with_material_threat"
    elif threat and threat.get("status") in ("defensible", "refuted_or_defended"):
        level = "refuted"
        classification = "apparent_trap_defeated_by_defense"
    elif mob.legal_moves > 2 and not hang:
        level = "refuted"
        classification = "not_trapped_safe_mobility"

    return _mech(
        kind="restricted_mobility",
        evidence_level=level,
        hypothesis=f"Piece on {chess.square_name(square)} may be trapped / restricted",
        relationships=[
            {"kind": "mobility", **mobility_wire(mob)},
            {"kind": "hanging", "value": hang},
            {"kind": "attackers", "value": attackers},
            {"kind": "defenders", "value": defenders},
            {"kind": "escape_moves", "value": [_move_obj(board, m) for m in escapes[:8]]},
            {"kind": "other_piece_resources_sampled", "value": other_resources},
            {"kind": "trapped_classification", "value": classification},
        ],
        candidate=_move_obj(board, capture) if capture else None,
        threat=threat,
        note=(
            "Low legal move count ≠ trapped. Escapes, defenses by other pieces, and counterplay were sampled, "
            "not exhaustively proven."
        ),
        limitations=[
            "Escape/defense coverage is bounded.",
            "Geometric mobility ≠ legal mobility.",
            "Do not treat apparently_trapped_in_scope as absolute.",
        ],
    )


def _overload_experimental(board: chess.Board, move: chess.Move) -> dict | None:
    """Lightweight experimental signal only — not a reliable detector."""
    # If a defender of two hanging-ish targets moves away or is diverted by capture.
    hang = [h for h in hanging_pieces(board)]
    if len(hang) < 1:
        return None
    # Experimental: after move, two new hangings appear sharing a former defender square.
    after = board.copy()
    after.push(move)
    new_h = [h for h in hanging_pieces(after) if h.piece.color != board.turn]
    if len(new_h) < 2:
        return None
    return _mech(
        kind="overload_experimental",
        evidence_level="hypothesis_proposed",
        hypothesis="Possible overloaded defender (experimental; not reliable)",
        relationships=[{"kind": "new_hanging_after", "value": [_piece_wire(after, h.piece.square) for h in new_h[:3]]}],
        candidate=_move_obj(board, move),
        note="Overload detection is experimental and must not be treated as established without further verification.",
        limitations=["Experimental mechanism; may be deferred or contradicted."],
    )


def _investigate_move_mechanisms(
    board: chess.Board,
    move: chess.Move,
    pool: EnginePool,
    budget: SharedBudget,
    *,
    kinds: set[str] | None = None,
) -> list[dict]:
    kinds = kinds or set(MECHANISM_KINDS)
    out: list[dict] = []
    order = [
        ("hanging_capture", _hanging_capture_mech),
        ("pin_exploitation", _pin_mech),
        ("fork", _fork_mech),
        ("clearance_discovery", _clearance_discovery_mech),
    ]
    for name, fn in order:
        if name not in kinds or budget.exhausted:
            continue
        hit = fn(board, move, pool, budget)
        if hit:
            out.append(hit)
        if len(out) >= budget.max_hypotheses:
            break
    if "overload_experimental" in kinds and len(out) < budget.max_hypotheses and not budget.exhausted:
        ov = _overload_experimental(board, move)
        if ov:
            out.append(ov)
    return out


def analyze_tactics(
    board: chess.Board,
    pool: EnginePool,
    *,
    objective: str = "identify_mechanisms",
    candidate_move: str | None = None,
    comparison_move: str | None = None,
    mechanism_hypothesis: str | None = None,
    focus_squares: list[str] | None = None,
) -> dict:
    if objective not in OBJECTIVES:
        raise ContractError("invalid_request", f"unknown objective {objective!r}; choose from {sorted(OBJECTIVES)}")
    if board.is_game_over():
        raise ContractError("invalid_request", "Cannot analyze tactics: the game is over.")

    budget = _budget()
    mechanisms: list[dict] = []
    notes = [
        "Mechanism support requires relationship↔consequence linkage within sampled defenses.",
        "Motif presence, engine preference, or a single PV line alone does not support a mechanism.",
        "Nested Threat Analysis charges this shared budget.",
        "supported_vs_sampled ≠ exhaustively forced.",
    ]
    focus: set[chess.Square] = set()
    if focus_squares:
        for s in focus_squares:
            try:
                focus.add(chess.parse_square(s))
            except ValueError:
                pass

    if objective == "investigate_trapped":
        if not focus:
            raise ContractError("invalid_request", "investigate_trapped requires focus_squares with the target piece square")
        sq = next(iter(focus))
        mechanisms.append(_trapped_investigation(board, sq, pool, budget))
        return _response(board, objective, mechanisms, budget, notes, candidate=None, comparison=None)

    # Resolve candidate
    move = None
    if candidate_move:
        move = parse_uci(candidate_move)
        if not is_legal(board, move):
            raise ContractError("invalid_request", f"{candidate_move} is not legal here")
    elif objective in ("explain_move", "investigate_hypothesis", "contrast_moves"):
        raise ContractError("invalid_request", f"{objective} requires candidate_move (UCI)")

    if objective == "identify_mechanisms" and move is None:
        # Seed from hanging captures / checks / engine tip under budget.
        from .threat_analysis import candidate_threat_moves

        cands = candidate_threat_moves(board)[: budget.max_candidates]
        if not cands and not budget.exhausted:
            disc = _search(pool, board, budget, multipv=2, role="identify_discovery")
            if disc and disc.lines and disc.lines[0].pv:
                cands = [(disc.lines[0].pv[0], "engine_candidate", {})]
        for mv, _kind, _meta in cands:
            if budget.exhausted:
                break
            mechanisms.extend(_investigate_move_mechanisms(board, mv, pool, budget))
            if len(mechanisms) >= budget.max_hypotheses:
                break
        if not mechanisms:
            mechanisms.append(
                _mech(
                    kind="hanging_capture",
                    evidence_level="unresolved",
                    hypothesis="No clear tactical mechanism candidate within budget",
                    relationships=[],
                    note="No hanging/pin/fork/clearance candidates established.",
                )
            )
        return _response(board, objective, mechanisms, budget, notes, candidate=None, comparison=None)

    assert move is not None
    cand_wire = _move_obj(board, move)

    # Hypothesis filter
    kind_filter: set[str] | None = None
    if mechanism_hypothesis:
        hyp = mechanism_hypothesis.lower()
        kind_filter = set()
        if "pin" in hyp:
            kind_filter.add("pin_exploitation")
        if "fork" in hyp or "double" in hyp:
            kind_filter.add("fork")
        if "hang" in hyp or "undefend" in hyp or "loose" in hyp:
            kind_filter.add("hanging_capture")
        if "clear" in hyp or "discover" in hyp or "x-ray" in hyp or "xray" in hyp:
            kind_filter.add("clearance_discovery")
        if "trap" in hyp or "restrict" in hyp or "mobil" in hyp:
            kind_filter.add("restricted_mobility")
        if "overload" in hyp or "deflect" in hyp:
            kind_filter.add("overload_experimental")
        if not kind_filter:
            kind_filter = None
        notes.append(f"Hypothesis filter from text: {mechanism_hypothesis!r}")

    if objective == "investigate_hypothesis" and kind_filter == {"restricted_mobility"} and focus:
        mechanisms.append(_trapped_investigation(board, next(iter(focus)), pool, budget))
    else:
        mechanisms.extend(_investigate_move_mechanisms(board, move, pool, budget, kinds=kind_filter))

    contrast = None
    if objective == "contrast_moves":
        if not comparison_move:
            raise ContractError("invalid_request", "contrast_moves requires comparison_move (UCI)")
        alt = parse_uci(comparison_move)
        if not is_legal(board, alt):
            raise ContractError("invalid_request", f"{comparison_move} is not legal here")
        alt_mechs = _investigate_move_mechanisms(board, alt, pool, budget)
        after_a = board.copy()
        after_a.push(move)
        after_b = board.copy()
        after_b.push(alt)
        contrast = {
            "candidate": cand_wire,
            "comparison": _move_obj(board, alt),
            "diff_candidate": relationship_diff(board, after_a, focus=focus or {move.to_square}),
            "diff_comparison": relationship_diff(board, after_b, focus=focus or {alt.to_square}),
            "comparison_mechanisms": alt_mechs,
            "caution": (
                "Relationship differences do not uniquely identify the cause of an evaluation gap. "
                "Multiple explanations may remain plausible."
            ),
        }
        notes.append("Contrastive relationship diffs attached; causality not uniquely established.")

    if not mechanisms:
        mechanisms.append(
            _mech(
                kind="hanging_capture",
                evidence_level="unresolved",
                hypothesis=mechanism_hypothesis or "No mechanism established for this move within budget",
                relationships=[],
                candidate=cand_wire,
                note="Unresolved explanation — do not invent positional reasoning to fill the gap.",
            )
        )

    return _response(
        board,
        objective,
        mechanisms,
        budget,
        notes,
        candidate=cand_wire,
        comparison=_move_obj(board, parse_uci(comparison_move)) if comparison_move and objective == "contrast_moves" else None,
        contrast=contrast,
        hypothesis=mechanism_hypothesis,
    )


def _response(
    board: chess.Board,
    objective: str,
    mechanisms: list[dict],
    budget: SharedBudget,
    notes: list[str],
    *,
    candidate: dict | None,
    comparison: dict | None,
    contrast: dict | None = None,
    hypothesis: str | None = None,
) -> dict:
    return {
        "objective": objective,
        "position": wire.position(board),
        "status": wire.status(game_status(board)),
        "candidate_move": candidate,
        "comparison_move": comparison,
        "mechanism_hypothesis": hypothesis,
        "mechanisms": mechanisms,
        "contrast": contrast,
        "budget": budget.as_wire(),
        "searches": list(budget.searches),
        "notes": notes,
        "semantics": {
            "evidence_levels": list(EVIDENCE_LEVELS),
            "mechanism_kinds": sorted(MECHANISM_KINDS),
            "forcedness": "none claimed; consequences are vs sampled defenses within shared budget",
            "composition": "Reuses Threat Analysis helpers under SharedBudget; no recursive HTTP",
        },
    }
