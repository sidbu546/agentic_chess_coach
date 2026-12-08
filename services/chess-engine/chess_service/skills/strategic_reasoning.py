"""StrategicReasoningSkill: positional opportunities and conditional plans (Phase 6D.3).

Distinguishes positional facts, strategic interpretations, opportunities, plans,
engine-supported viability, and explanations. Does not recreate Stockfish eval.
Composes ReviewMove/compare-style searches, relationship diffs, and optional
threat screening under a shared budget.
"""
from __future__ import annotations

from typing import Any
from uuid import uuid4

import chess

from ..engine.budgets import STRATEGIC_REASONING_NODES
from ..engine.pool import EnginePool
from ..engine.search import _request, line_for_move
from ..engine.types import EngineTimeout, EngineUnavailable
from ..errors import ContractError, engine_timeout, engine_unavailable
from ..handlers import contract_v02 as wire
from ..rules.board import is_legal, parse_uci
from ..rules.mobility import legal_moves_from, mobility_wire, piece_mobility
from ..rules.relationship_diff import relationship_diff
from ..rules.status import game_status
from ..rules.structure import (
    candidate_outpost_squares,
    file_pawns,
    isolated_pawns,
    passed_pawns,
    structure_snapshot,
    undeveloped_minors,
)
from .shared_budget import SharedBudget
from .threat_analysis import investigate_threat_candidate

MAX_ENGINE_CALLS = 10
MAX_CANDIDATES = 4
MAX_DEFENSES = 3
MAX_HYPOTHESES = 4
BUDGET_NAME = "strategic_reasoning"

OBJECTIVES = frozenset(
    {
        "assess_opportunities",
        "investigate_plan",
        "explain_quiet_move",
        "compare_alternatives",
        "investigate_piece_improvement",
        "investigate_pawn_break",
        "investigate_exchange",
    }
)

EVIDENCE_LEVELS = (
    "positional_fact",
    "strategic_interpretation",
    "opportunity_proposed",
    "plan_proposed",
    "engine_supported_viability",
    "supported_in_scope",
    "refuted",
    "unresolved",
)


def _budget() -> SharedBudget:
    return SharedBudget(
        name=BUDGET_NAME,
        nodes=STRATEGIC_REASONING_NODES,
        max_engine_calls=MAX_ENGINE_CALLS,
        max_candidates=MAX_CANDIDATES,
        max_defenses=MAX_DEFENSES,
        max_hypotheses=MAX_HYPOTHESES,
    )


def _search(pool: EnginePool, board: chess.Board, budget: SharedBudget, *, multipv: int = 1, role: str = "strategy_search", root_moves=None):
    if budget.exhausted:
        return None
    try:
        result = pool.search(_request(board, budget.limit(), multipv=multipv, root_moves=root_moves))
    except EngineTimeout as exc:
        raise engine_timeout(str(exc)) from exc
    except EngineUnavailable as exc:
        raise engine_unavailable(str(exc)) from exc
    budget.charge(result, role=role, multipv=multipv, root_moves=list(root_moves) if root_moves else None)
    return result


def _move_obj(board: chess.Board, move: chess.Move) -> dict:
    return {"uci": move.uci(), "san": board.san(move)}


def _plan(
    *,
    objective: str,
    hypothesis: str,
    evidence_level: str,
    facts: list[dict],
    candidate_moves: list[dict] | None = None,
    preconditions: list[str] | None = None,
    opponent_resources: list[str] | None = None,
    structural_changes: dict | None = None,
    engine: dict | None = None,
    tactical_screen: dict | None = None,
    competing: list[str] | None = None,
    note: str = "",
    limitations: list[str] | None = None,
) -> dict[str, Any]:
    return {
        "id": f"s-{uuid4().hex[:8]}",
        "strategic_objective": objective,
        "hypothesis": hypothesis,
        "evidence_level": evidence_level,
        "positional_facts": facts,
        "candidate_first_moves": candidate_moves or [],
        "preconditions": preconditions or [],
        "opponent_resources": opponent_resources or ["contest the plan", "ignore if not forced"],
        "structural_changes": structural_changes,
        "engine_viability": engine,
        "tactical_screen": tactical_screen,
        "competing_interpretations": competing or [],
        "note": note,
        "forcedness_claim": "none",
        "limitations": limitations
        or [
            "Positional fact ≠ strategic importance.",
            "Engine preference ≠ unique strategic explanation.",
            "Feature improvement after a move ≠ proven causality.",
            "Illustrative continuations are not forced opponent replies.",
        ],
    }


def _open_file_opportunities(board: chess.Board) -> list[dict]:
    out = []
    for fp in file_pawns(board):
        if not fp.is_open and fp.semi_open_for is None:
            continue
        name = chess.FILE_NAMES[fp.file]
        kind = "open" if fp.is_open else "semi_open"
        # Entry squares: ranks 6/7 for white perspective on open files — candidate only.
        entries = []
        for rank in (5, 6, 7) if board.turn == chess.WHITE else (0, 1, 2):
            sq = chess.square(fp.file, rank)
            if board.piece_at(sq) is None:
                entries.append(chess.square_name(sq))
        # Rooks that can reach the file
        rook_cands = []
        for sq in board.pieces(chess.ROOK, board.turn):
            for m in board.legal_moves:
                if m.from_square == sq and chess.square_file(m.to_square) == fp.file:
                    rook_cands.append(_move_obj(board, m))
                    break
        out.append(
            {
                "file": name,
                "kind": kind,
                "open_for": None if fp.is_open else ("white" if fp.semi_open_for else "black"),
                "candidate_entry_squares": entries[:4],
                "rook_file_moves_sampled": rook_cands[:3],
                "limitation": "Open/semi-open file ≠ useful entry or uncontestable occupation.",
            }
        )
    return out


def _pawn_break_candidates(board: chess.Board) -> list[chess.Move]:
    """Legal pawn advances that capture or advance two steps / confront opposing pawns."""
    cands = []
    for m in board.legal_moves:
        p = board.piece_at(m.from_square)
        if p is None or p.piece_type != chess.PAWN:
            continue
        # Central-ish breaks and captures
        to_file, to_rank = chess.square_file(m.to_square), chess.square_rank(m.to_square)
        if board.is_capture(m) or to_file in (3, 4) or abs(to_rank - chess.square_rank(m.from_square)) == 2:
            cands.append(m)
    return cands[:8]


def _score_line(result, uci: str):
    line = line_for_move(result, uci) if result else None
    if line is None:
        return None
    return line.score_white


def _engine_compare_moves(
    board: chess.Board,
    moves: list[chess.Move],
    pool: EnginePool,
    budget: SharedBudget,
) -> dict | None:
    if budget.exhausted or not moves:
        return None
    # Discovery + restricted compare pattern (same as compare endpoint spirit).
    discovery = _search(pool, board, budget, multipv=1, role="strategy_discovery")
    if discovery is None or not discovery.lines:
        return None
    best_uci = discovery.lines[0].pv[0].uci()
    union = []
    seen = set()
    for u in [best_uci, *[m.uci() for m in moves]]:
        if u not in seen and is_legal(board, chess.Move.from_uci(u)):
            seen.add(u)
            union.append(u)
    restricted = _search(
        pool, board, budget, multipv=len(union), role="strategy_compare", root_moves=union
    )
    if restricted is None:
        return None
    lines = []
    best_score = discovery.lines[0].score_white
    for m in moves:
        line = line_for_move(restricted, m.uci())
        lines.append(
            {
                "move": _move_obj(board, m),
                "score": line.score_white if line else None,
                "is_best": m.uci() == best_uci,
                "in_restricted_search": line is not None,
            }
        )
    return {
        "best_move": {"uci": best_uci, "san": board.san(chess.Move.from_uci(best_uci))},
        "best_score": best_score,
        "lines": lines,
        "note": "Engine viability within skill budget — not a complete strategic explanation.",
    }


def _tactical_screen(board: chess.Board, move: chess.Move, pool: EnginePool, budget: SharedBudget) -> dict | None:
    if budget.exhausted:
        return {"skipped": True, "reason": "budget exhausted"}
    # Cheap hanging check after move + optional threat investigate if capture/check
    after = board.copy()
    after.push(move)
    from ..rules.relations import hanging_pieces

    # Side that just moved: not after.turn
    own_hang = [h for h in hanging_pieces(after) if h.piece.color != after.turn]
    own_hang_pieces = [h for h in own_hang if h.piece.piece_type != chess.PAWN]
    threat = None
    if (board.is_capture(move) or board.gives_check(move)) and not budget.exhausted:
        threat = investigate_threat_candidate(board, move, "strategy_screen", {}, pool, budget)
    return {
        "own_pieces_hanging_after": [
            {"square": chess.square_name(h.piece.square), "type": chess.piece_name(h.piece.piece_type)} for h in own_hang[:4]
        ],
        "own_non_pawn_hanging_after": [
            {"square": chess.square_name(h.piece.square), "type": chess.piece_name(h.piece.piece_type)}
            for h in own_hang_pieces[:4]
        ],
        "threat_status": None if not threat else threat.get("status"),
        "consequence_kind": None if not threat else threat.get("consequence_kind"),
        "note": (
            "Tactical screen is bounded; absence of hanging ≠ safe plan. "
            "Hanging pawns after tension/breaks are not automatic refutations."
        ),
    }


def _score_cp(score) -> int | None:
    if score is None:
        return None
    if isinstance(score, dict):
        if score.get("type") == "mate":
            # Prefer large signed mate distance proxy
            val = int(score.get("value") or 0)
            return 100000 if val > 0 else -100000
        return int(score.get("value") or 0)
    return None


def _investigate_candidate_plan(
    board: chess.Board,
    move: chess.Move,
    *,
    objective: str,
    hypothesis: str,
    facts: list[dict],
    pool: EnginePool,
    budget: SharedBudget,
    competing: list[str] | None = None,
) -> dict:
    after = board.copy()
    after.push(move)
    diff = relationship_diff(board, after, focus={move.from_square, move.to_square})
    engine = _engine_compare_moves(board, [move], pool, budget)
    screen = _tactical_screen(board, move, pool, budget)
    level = "plan_proposed"
    line0 = ((engine or {}).get("lines") or [None])[0]
    in_search = bool(line0 and line0.get("in_restricted_search"))
    is_best = bool(line0 and line0.get("is_best"))
    cand_cp = _score_cp((line0 or {}).get("score"))
    best_cp = _score_cp((engine or {}).get("best_score"))
    # Large eval gap vs best (same POV white) → not viable as preferred plan
    gap = None if cand_cp is None or best_cp is None else best_cp - cand_cp
    # White-to-move board: positive gap means candidate worse for white.
    # Black-to-move: scores still white POV, so worse for black means cand_cp higher than best.
    stm_white = board.turn == chess.WHITE
    clearly_worse = gap is not None and ((gap > 80) if stm_white else (gap < -80))

    if in_search and not clearly_worse:
        level = "engine_supported_viability"
    elif in_search and clearly_worse:
        level = "unresolved"

    hang_non_pawn = bool((screen or {}).get("own_non_pawn_hanging_after"))
    if hang_non_pawn and not board.gives_check(move):
        if is_best:
            level = "unresolved"
        else:
            level = "refuted"
    if screen and screen.get("threat_status") in ("defensible", "refuted_or_defended") and board.is_capture(move):
        if objective in ("pawn_break", "exchange", "investigate_pawn_break", "investigate_exchange"):
            level = "refuted"
    # supported_in_scope: only when the candidate is (near) engine-best under budget,
    # no non-pawn hang, and linked non-snapshot facts — never from feature presence alone.
    nontrivial_facts = [f for f in facts if f.get("kind") not in (None, "structure_snapshot")]
    near_best = is_best or (gap is not None and abs(gap) <= 20)
    if (
        level == "engine_supported_viability"
        and not hang_non_pawn
        and near_best
        and nontrivial_facts
    ):
        level = "supported_in_scope"
    elif clearly_worse and hang_non_pawn:
        level = "refuted"
    elif clearly_worse and level not in ("refuted",):
        # Premature attacks / inferior plans stay unresolved or refuted lightly
        level = "refuted" if gap is not None and abs(gap) > 150 else "unresolved"

    return _plan(
        objective=objective,
        hypothesis=hypothesis,
        evidence_level=level,
        facts=facts,
        candidate_moves=[_move_obj(board, move)],
        structural_changes=diff,
        engine=engine,
        tactical_screen=screen,
        competing=competing,
        note="Plan is conditional; illustrative diffs/searches do not force opponent replies.",
    )


def analyze_strategy(
    board: chess.Board,
    pool: EnginePool,
    *,
    objective: str = "assess_opportunities",
    candidate_move: str | None = None,
    comparison_move: str | None = None,
    strategic_hypothesis: str | None = None,
    focus_squares: list[str] | None = None,
) -> dict:
    if objective not in OBJECTIVES:
        raise ContractError("invalid_request", f"unknown objective {objective!r}; choose from {sorted(OBJECTIVES)}")
    if board.is_game_over():
        raise ContractError("invalid_request", "Cannot analyze strategy: the game is over.")

    budget = _budget()
    notes = [
        "Positional fact ≠ strategic importance.",
        "Engine preference ≠ unique strategic explanation.",
        "Feature differences after a move do not establish causality.",
        "Plans are conditional objectives; continuations are illustrative, not forced.",
        "Nested threat screens charge this shared budget.",
    ]
    structure = structure_snapshot(board)
    opportunities: list[dict] = []
    plans: list[dict] = []
    focus: set[chess.Square] = set()
    if focus_squares:
        for s in focus_squares:
            try:
                focus.add(chess.parse_square(s))
            except ValueError:
                pass

    color = board.turn
    color_name = "white" if color else "black"

    # --- Fact gathering ---
    file_ops = _open_file_opportunities(board)
    isol = isolated_pawns(board, not color)  # enemy isolates as potential targets
    own_isol = isolated_pawns(board, color)
    passed = passed_pawns(board, color)
    undeveloped = undeveloped_minors(board, color)
    outposts = candidate_outpost_squares(board, color, max_n=4)

    def add_opp(kind: str, hyp: str, facts: list[dict], level: str = "opportunity_proposed"):
        if len(opportunities) >= budget.max_hypotheses:
            return
        opportunities.append(
            {
                "id": f"o-{uuid4().hex[:8]}",
                "kind": kind,
                "hypothesis": hyp,
                "evidence_level": level,
                "positional_facts": facts,
                "note": "Opportunity proposed for investigation — not a conclusion.",
            }
        )

    if objective == "assess_opportunities" or objective.startswith("investigate"):
        # Diversify opportunity kinds within hypothesis budget (avoid open-file flooding).
        for fo in file_ops[:1]:
            if fo["rook_file_moves_sampled"] or fo["candidate_entry_squares"]:
                add_opp(
                    "open_file",
                    f"Occupy/contest the {fo['kind']} {fo['file']}-file if entry squares are useful",
                    [{"kind": "file", **fo}],
                    "opportunity_proposed" if fo["rook_file_moves_sampled"] else "strategic_interpretation",
                )
        for op in outposts[:2]:
            add_opp(
                "outpost_candidate",
                f"Square {op['square']} is not attacked by enemy pawns (candidate outpost — not proven useful)",
                [{"kind": "candidate_outpost", **op}],
                "strategic_interpretation",
            )
        for sq in isol[:1]:
            add_opp(
                "isolated_pawn_target",
                f"Enemy isolated pawn on {chess.square_name(sq)} may be a target (or provide activity — investigate)",
                [{"kind": "isolated_pawn", "square": chess.square_name(sq), "color": "black" if color else "white"}],
                "strategic_interpretation",
            )
        for sq in passed[:1]:
            add_opp(
                "passed_pawn",
                f"Passed pawn on {chess.square_name(sq)} may justify advance/support plans",
                [{"kind": "passed_pawn", "square": chess.square_name(sq), "color": color_name}],
                "positional_fact",
            )
        if undeveloped:
            add_opp(
                "development",
                f"Undeveloped minors remain on home squares: {', '.join(undeveloped)}",
                [{"kind": "undeveloped_minors", "pieces": undeveloped, "color": color_name}],
                "positional_fact",
            )

    # Piece improvement focus
    if objective in ("assess_opportunities", "investigate_piece_improvement") and (focus or objective == "assess_opportunities"):
        squares = list(focus) if focus else []
        if not squares:
            # Sample a restricted non-pawn piece
            for sq in chess.SQUARES:
                p = board.piece_at(sq)
                if p is None or p.color != color or p.piece_type in (chess.PAWN, chess.KING):
                    continue
                mob = piece_mobility(board, sq)
                if mob and mob.legal_moves <= 2:
                    squares.append(sq)
                    break
        for sq in squares[:2]:
            mob = piece_mobility(board, sq)
            if not mob:
                continue
            facts = [{"kind": "mobility", **mobility_wire(mob)}]
            moves = legal_moves_from(board, sq)[:3]
            if objective == "investigate_piece_improvement" or moves:
                if moves and not budget.exhausted:
                    plans.append(
                        _investigate_candidate_plan(
                            board,
                            moves[0],
                            objective="piece_improvement",
                            hypothesis=f"Improve {chess.piece_name(mob.piece.piece_type)} on {chess.square_name(sq)}",
                            facts=facts,
                            pool=pool,
                            budget=budget,
                            competing=["Piece should stay for defense", "Tactical duties prevent relocating"],
                        )
                    )
                else:
                    add_opp(
                        "piece_improvement",
                        f"Restricted {chess.piece_name(mob.piece.piece_type)} on {chess.square_name(sq)} — investigate destinations without abandoning duties",
                        facts,
                    )

    # Candidate move driven objectives
    move = None
    if candidate_move:
        move = parse_uci(candidate_move)
        if not is_legal(board, move):
            raise ContractError("invalid_request", f"{candidate_move} is not legal here")

    if objective in ("explain_quiet_move", "investigate_plan", "investigate_pawn_break", "investigate_exchange"):
        if move is None:
            raise ContractError("invalid_request", f"{objective} requires candidate_move (UCI)")
        hyp = strategic_hypothesis or f"Investigate strategic point of {_move_obj(board, move)['san']}"
        facts: list[dict] = [{"kind": "structure_snapshot", "summary": structure}]
        if board.piece_at(move.from_square) and board.piece_at(move.from_square).piece_type == chess.PAWN:
            facts.append({"kind": "pawn_move", "move": _move_obj(board, move)})
        # Attach relevant open-file / isolate facts if related
        for fo in file_ops:
            if chess.square_file(move.to_square) == chess.FILE_NAMES.index(fo["file"]) or chess.square_file(move.from_square) == chess.FILE_NAMES.index(fo["file"]):
                facts.append({"kind": "file", **fo})
        plans.append(
            _investigate_candidate_plan(
                board,
                move,
                objective=objective.replace("investigate_", "").replace("explain_", ""),
                hypothesis=hyp,
                facts=facts[:6],
                pool=pool,
                budget=budget,
                competing=["Tactical alternative is stronger", "Multiple plans are comparable"],
            )
        )

    if objective == "compare_alternatives":
        if move is None or not comparison_move:
            raise ContractError("invalid_request", "compare_alternatives requires candidate_move and comparison_move")
        alt = parse_uci(comparison_move)
        if not is_legal(board, alt):
            raise ContractError("invalid_request", f"{comparison_move} is not legal here")
        eng = _engine_compare_moves(board, [move, alt], pool, budget)
        after_a = board.copy()
        after_a.push(move)
        after_b = board.copy()
        after_b.push(alt)
        plans.append(
            _plan(
                objective="practical_comparison",
                hypothesis=strategic_hypothesis
                or f"Compare practical/strategic differences between {_move_obj(board, move)['san']} and {_move_obj(board, alt)['san']}",
                evidence_level="engine_supported_viability" if eng else "plan_proposed",
                facts=[{"kind": "structure_snapshot", "summary": structure}],
                candidate_moves=[_move_obj(board, move), _move_obj(board, alt)],
                structural_changes={
                    "candidate": relationship_diff(board, after_a),
                    "comparison": relationship_diff(board, after_b),
                    "caution": "Diffs show changed facts — not unique causes of any eval gap.",
                },
                engine=eng,
                competing=["Moves may be practically equal with different complexity"],
                note="Do not invent objective superiority when engine gap is small; describe trade-offs.",
            )
        )

    if objective == "investigate_pawn_break" and move is None:
        breaks = _pawn_break_candidates(board)
        for m in breaks[:2]:
            if budget.exhausted:
                break
            plans.append(
                _investigate_candidate_plan(
                    board,
                    m,
                    objective="pawn_break",
                    hypothesis=f"Pawn break {_move_obj(board, m)['san']} may open lines / change structure",
                    facts=[{"kind": "pawn_break_candidate", "move": _move_obj(board, m)}],
                    pool=pool,
                    budget=budget,
                    competing=["Break opens opponent counterplay", "Prepare before breaking"],
                )
            )

    if objective == "assess_opportunities" and not plans and file_ops:
        # Investigate one rook-to-file move if available
        for fo in file_ops:
            if fo["rook_file_moves_sampled"] and not budget.exhausted:
                uci = fo["rook_file_moves_sampled"][0]["uci"]
                m = chess.Move.from_uci(uci)
                plans.append(
                    _investigate_candidate_plan(
                        board,
                        m,
                        objective="open_file_occupation",
                        hypothesis=f"Place a rook on the {fo['kind']} {fo['file']}-file",
                        facts=[{"kind": "file", **fo}],
                        pool=pool,
                        budget=budget,
                        competing=["Opponent contests the file", "No useful entry square"],
                    )
                )
                break

    if not opportunities and not plans:
        plans.append(
            _plan(
                objective="unresolved",
                hypothesis=strategic_hypothesis or "No clear strategic mechanism established within budget",
                evidence_level="unresolved",
                facts=[{"kind": "structure_snapshot", "summary": structure}],
                note="Unresolved is a valid outcome — do not invent positional narratives.",
            )
        )

    return {
        "objective": objective,
        "position": wire.position(board),
        "status": wire.status(game_status(board)),
        "candidate_move": None if move is None else _move_obj(board, move),
        "comparison_move": (
            _move_obj(board, parse_uci(comparison_move))
            if comparison_move and objective == "compare_alternatives"
            else None
        ),
        "strategic_hypothesis": strategic_hypothesis,
        "positional_facts": {
            "structure": structure,
            "open_files": file_ops,
            "enemy_isolated": [chess.square_name(s) for s in isol],
            "own_isolated": [chess.square_name(s) for s in own_isol],
            "own_passed": [chess.square_name(s) for s in passed],
            "undeveloped_minors": undeveloped,
            "candidate_outposts": outposts,
        },
        "opportunities": opportunities,
        "plans": plans,
        "budget": budget.as_wire(),
        "searches": list(budget.searches),
        "notes": notes,
        "semantics": {
            "positional_fact": "Mechanically established board feature.",
            "strategic_interpretation": "Conditional reading of why a fact may matter.",
            "strategic_opportunity": "Objective that deserves investigation.",
            "strategic_plan": "Conditional objective + candidates + resources + risks.",
            "engine_supported_viability": "Search evidence of reasonable soundness in scope.",
            "strategic_explanation": "Evidence-supported account — not motif dump or eval paraphrase.",
            "evidence_levels": list(EVIDENCE_LEVELS),
            "forcedness": "none claimed",
        },
    }
