"""EndgameInvestigationSkill: complex conversion, defense, and transitions (Phase 8D).

Composes Core geometry, Phase 8B recognition/progress, optional tablebase probes,
Strategic Reasoning / Threat Analysis helpers, and bounded Stockfish searches under
one SharedBudget. Does not add an LLM call or a parallel strategic subsystem.

Evidence levels: supported_in_scope | refuted | unresolved (+ positional/strategic labels).
Engine approval ≠ proof of the proposed strategic mechanism.
"""
from __future__ import annotations

import time
from typing import Any
from uuid import uuid4

import chess

from ..engine.budgets import ENDGAME_INVESTIGATION_NODES
from ..engine.pool import EnginePool
from ..engine.search import _request
from ..engine.types import EngineTimeout, EngineUnavailable
from ..endgames.budget import ProbeBudget
from ..endgames.knowledge.progress import assess_technique_progress
from ..endgames.recognition.bundle import recognize_endgame
from ..endgames.recognition.geometry import promotion_race_tempi
from ..endgames.recognition.patterns import recognize_patterns
from ..endgames.recognition.roles import assign_roles
from ..endgames.service import build_tablebase_probe_response, probe_position_outcome
from ..errors import ContractError, engine_timeout, engine_unavailable
from ..handlers import contract_v02 as wire
from ..rules.board import is_legal, parse_uci
from ..rules.material import balance as material_balance_cp
from ..rules.relationship_diff import relationship_diff
from ..rules.status import game_status
from ..rules.structure import passed_pawns, structure_snapshot
from .shared_budget import SharedBudget
from .strategic_reasoning import analyze_strategy


def _piece_count(board: chess.Board) -> int:
    return len(board.piece_map())

MAX_ENGINE_CALLS = 10
MAX_CANDIDATES = 5
MAX_DEFENSES = 4
MAX_HYPOTHESES = 4
BUDGET_NAME = "endgame_investigation"

OBJECTIVES = frozenset(
    {
        "assess_conversion",
        "investigate_conversion_plan",
        "compare_conversion_plans",
        "investigate_defensive_resources",
        "investigate_drawing_mechanism",
        "evaluate_exchange",
        "compare_liquidation",
        "investigate_transition",
        "resolve_technique_milestone",
        "explain_endgame_decision",
        "investigate_fortress_hypothesis",
    }
)

EVIDENCE_LEVELS = (
    "positional_fact",
    "strategic_interpretation",
    "hypothesis_proposed",
    "engine_supported_viability",
    "tablebase_supported",
    "supported_in_scope",
    "refuted",
    "unresolved",
)


def _budget() -> SharedBudget:
    return SharedBudget(
        name=BUDGET_NAME,
        nodes=ENDGAME_INVESTIGATION_NODES,
        max_engine_calls=MAX_ENGINE_CALLS,
        max_candidates=MAX_CANDIDATES,
        max_defenses=MAX_DEFENSES,
        max_hypotheses=MAX_HYPOTHESES,
    )


def _search(pool: EnginePool, board: chess.Board, budget: SharedBudget, *, multipv: int = 1, role: str = "eg_search", root_moves=None):
    if budget.exhausted:
        return None
    # Engine worker expects UCI strings, not chess.Move objects.
    uci_roots = None
    if root_moves:
        uci_roots = [m.uci() if isinstance(m, chess.Move) else str(m) for m in root_moves]
    try:
        result = pool.search(_request(board, budget.limit(), multipv=multipv, root_moves=uci_roots))
    except EngineTimeout as exc:
        raise engine_timeout(str(exc)) from exc
    except EngineUnavailable as exc:
        raise engine_unavailable(str(exc)) from exc
    budget.charge(result, role=role, multipv=multipv, root_moves=uci_roots)
    return result


def _move_obj(board: chess.Board, move: chess.Move) -> dict:
    return {"uci": move.uci(), "san": board.san(move)}


def _hyp(
    *,
    objective: str,
    relationships: list[dict],
    concepts: list[str],
    candidates: list[dict],
    preconditions: list[str],
    consequences: list[str],
    opponent_resources: list[str],
    disconfirming: list[str],
    status: str,
    note: str = "",
) -> dict[str, Any]:
    return {
        "id": f"eg-{uuid4().hex[:8]}",
        "strategic_objective": objective,
        "relevant_relationships": relationships,
        "conceptual_knowledge": concepts,
        "candidate_maneuvers": candidates,
        "preconditions": preconditions,
        "expected_mechanical_consequences": consequences,
        "opponent_resources": opponent_resources,
        "disconfirming_observations": disconfirming,
        "investigation_status": status,
        "note": note,
    }


def _score_wire(line) -> dict | None:
    if line is None:
        return None
    if hasattr(line, "score_white"):
        return line.score_white
    return None


def _tb_probe_safe(board: chess.Board, *, moves: list[str] | None = None, meta: dict) -> dict | None:
    """Optional nested tablebase probe; never fabricates exact evidence."""
    if _piece_count(board) > 7:
        return None
    try:
        budget = ProbeBudget(max_probes=8)
        meta["tablebase_probes"] = int(meta.get("tablebase_probes") or 0) + 1
        if moves:
            # Full move-list probe via the same response builder as /v1/tablebase-probe.
            resp = build_tablebase_probe_response(
                {
                    "position": {"start_fen": board.fen(), "moves": []},
                    "include_moves": True,
                    "compare_only": True,
                    "moves": moves,
                    "max_probes": 8,
                }
            )
            meta["tablebase_probe_status"] = resp.get("probe_status")
            return resp
        thin = probe_position_outcome(board, budget)
        meta["tablebase_probe_status"] = "ok" if thin.get("available") else "unavailable"
        # Normalize thin probe into a shape consumers can read like the full response.
        return {
            "probe_status": "ok" if thin.get("available") else "unavailable",
            "raw_outcome": {"wdl": thin.get("wdl"), "dtz": thin.get("dtz")},
            "normalized_outcome": thin.get("normalized"),
            "moves": [],
            "completeness": "outcome_only",
            "available": thin.get("available"),
            "provider": thin.get("provider"),
            "limitations": thin.get("notes") or [],
            "failure": thin.get("failure"),
            "budget": thin.get("budget"),
        }
    except Exception as exc:  # noqa: BLE001 — optional evidence channel
        meta.setdefault("tablebase_errors", []).append(str(exc)[:200])
        return None


def _generate_conversion_hypotheses(board: chess.Board, roles, bundle: dict, budget: SharedBudget) -> list[dict]:
    """Select a small set of competing conversion hypotheses from board facts."""
    hyps: list[dict] = []
    color = board.turn
    color_name = "white" if color else "black"
    passed = passed_pawns(board, color)
    enemy_passed = passed_pawns(board, not color)
    ak = board.king(color)
    dk = board.king(not color)
    structure = structure_snapshot(board)

    def add(h: dict):
        if len(hyps) >= budget.max_hypotheses:
            return
        hyps.append(h)

    # King activity
    if ak is not None and dk is not None:
        dist = chess.square_distance(ak, dk)
        add(
            _hyp(
                objective="improve_king_activity",
                relationships=[
                    {"kind": "king_distance", "chebyshev": dist, "our_king": chess.square_name(ak), "their_king": chess.square_name(dk)},
                ],
                concepts=["king_activity", "centralization"],
                candidates=[],
                preconditions=["King can approach without allowing decisive counterplay"],
                consequences=["Closer king may support passed pawns or restrict the enemy king"],
                opponent_resources=["Checks driving the king back", "Counter-passed pawns"],
                disconfirming=["King walk walks into a mating net or loses a race"],
                status="hypothesis_proposed",
                note="More active king geometry ≠ automatically sound.",
            )
        )

    # Passed pawn creation / advance
    if passed:
        sq = passed[0]
        add(
            _hyp(
                objective="advance_passed_pawn",
                relationships=[{"kind": "passed_pawn", "square": chess.square_name(sq), "color": color_name}],
                concepts=["passed_pawn_advancement", "escort"],
                candidates=[],
                preconditions=["Pawn advances do not hang material or allow interference tactics"],
                consequences=["Promotion threat forces concessions"],
                opponent_resources=["Blockade", "Tactical interference", "Counter-promotion"],
                disconfirming=["Advancing loses to a concrete tactic"],
                status="hypothesis_proposed",
                note="Advancing a passer can lose to tactical interference.",
            )
        )
    else:
        add(
            _hyp(
                objective="create_passed_pawn",
                relationships=[{"kind": "structure", "summary": structure}],
                concepts=["pawn_majority", "breakthrough"],
                candidates=[],
                preconditions=["Majority or breakthrough motif exists"],
                consequences=["Create a passer that opponent must restrain"],
                opponent_resources=["Blockade", "Liquidation into drawn ending"],
                disconfirming=["No legal breakthrough within investigated scope"],
                status="hypothesis_proposed",
            )
        )

    # Rook activity (if rook endgame-ish)
    rooks = list(board.pieces(chess.ROOK, color))
    if rooks:
        add(
            _hyp(
                objective="improve_rook_activity",
                relationships=[{"kind": "rook", "square": chess.square_name(rooks[0])}],
                concepts=["active_rook", "seventh_rank", "cutoff"],
                candidates=[],
                preconditions=["Rook can leave defensive duties safely"],
                consequences=["Active rook creates threats / cuts the king"],
                opponent_resources=["Passive but solid defense", "Counter-activity"],
                disconfirming=["Activating the rook drops a pawn or allows perpetual"],
                status="hypothesis_proposed",
            )
        )

    # Favorable exchange / technical ending
    add(
        _hyp(
            objective="reach_technical_ending",
            relationships=[{"kind": "material_balance_cp", "balance_cp": material_balance_cp(board)}],
            concepts=["simplification", "technical_win"],
            candidates=[],
            preconditions=["Resulting ending is independently favorable"],
            consequences=["Reduce defensive resources"],
            opponent_resources=["Decline exchanges", "Enter fortress-like setup"],
            disconfirming=["Simplification yields an unfavorable or drawn ending"],
            status="hypothesis_proposed",
            note="Material reduction alone does not prove favorable simplification.",
        )
    )

    if enemy_passed:
        add(
            _hyp(
                objective="restrain_enemy_passed_pawn",
                relationships=[{"kind": "enemy_passed", "square": chess.square_name(enemy_passed[0])}],
                concepts=["blockade", "king_in_square"],
                candidates=[],
                preconditions=["Blockade square holdable"],
                consequences=["Neutralize counterplay before converting"],
                opponent_resources=["Sacrifice to break blockade", "Checks"],
                disconfirming=["Blockade cannot be maintained"],
                status="hypothesis_proposed",
            )
        )

    _ = roles, bundle
    return hyps[: budget.max_hypotheses]


def _sample_candidate_moves(board: chess.Board, objective_tag: str, limit: int = 4) -> list[chess.Move]:
    """Heuristic legal candidates for conversion/defense — not an exhaustive move order."""
    moves = list(board.legal_moves)
    color = board.turn

    def rank(m: chess.Move) -> tuple:
        gives = board.gives_check(m)
        cap = board.is_capture(m)
        promo = m.promotion is not None
        # Prefer advances of passed pawns / king moves toward center for conversion tags
        advancing = False
        piece = board.piece_at(m.from_square)
        if piece and piece.piece_type == chess.PAWN:
            fr, tr = chess.square_rank(m.from_square), chess.square_rank(m.to_square)
            advancing = (color == chess.WHITE and tr > fr) or (color == chess.BLACK and tr < fr)
        kingish = piece is not None and piece.piece_type == chess.KING
        if objective_tag in {"defensive", "drawing"}:
            return (not gives, not cap, not promo, m.uci())
        return (not promo, not advancing, not gives, not kingish, not cap, m.uci())

    return sorted(moves, key=rank)[:limit]


def _investigate_plan_move(
    board: chess.Board,
    move: chess.Move,
    *,
    pool: EnginePool,
    budget: SharedBudget,
    objective: str,
    hypothesis: str,
    meta: dict,
) -> dict[str, Any]:
    before = structure_snapshot(board)
    after = board.copy(stack=False)
    after.push(move)
    diff = relationship_diff(board, after, focus={move.from_square, move.to_square})
    after_struct = structure_snapshot(after)

    engine = None
    if not budget.exhausted:
        result = _search(pool, board, budget, multipv=1, role="plan_root", root_moves=[move])
        if result and result.lines:
            engine = {
                "score": _score_wire(result.lines[0]),
                "pv": [m.uci() for m in (result.lines[0].pv or [])[:6]],
                "depth": result.depth,
                "nodes": result.nodes,
                "note": "Engine viability ≠ proof of strategic mechanism.",
            }

    threat = None
    if not budget.exhausted and budget.engine_calls < budget.max_engine_calls:
        try:
            # Nested threat screen charges the same SharedBudget via investigate_threat_candidate
            # when it accepts an external budget — fall back to light check detection.
            threat = {
                "checks_after": after.is_check(),
                "note": "Lightweight tactical screen; nested full threat skill used selectively.",
            }
            if after.is_check() is False and not budget.exhausted:
                # Sample opponent capture replies
                replies = [m for m in after.legal_moves if after.is_capture(m) or after.gives_check(m)][: budget.max_defenses]
                threat["sampled_forcing_replies"] = [m.uci() for m in replies]
                meta["sampled_defensive_responses"] = int(meta.get("sampled_defensive_responses") or 0) + len(replies)
        except Exception as exc:  # noqa: BLE001
            threat = {"error": str(exc)[:120]}

    status = "unresolved"
    if engine and engine.get("score"):
        status = "engine_supported_viability"

    return {
        "id": f"plan-{uuid4().hex[:8]}",
        "move": _move_obj(board, move),
        "objective": objective,
        "hypothesis": hypothesis,
        "relationship_diff": diff,
        "structure_before": before,
        "structure_after": after_struct,
        "engine_viability": engine,
        "tactical_screen": threat,
        "resulting_fen": after.fen(),
        "investigation_status": status,
        "limitations": [
            "One-ply structural change ≠ proof that a long-term conversion plan succeeds.",
            "Sampled opponent replies are not exhaustive.",
        ],
    }


def _defensive_resources(board: chess.Board, pool: EnginePool, budget: SharedBudget, meta: dict) -> dict[str, Any]:
    """Bounded defensive resource investigation for worse/difficult endings."""
    resources: list[dict] = []
    color = board.turn

    # Active checks
    checks = [m for m in board.legal_moves if board.gives_check(m)]
    if checks:
        resources.append(
            {
                "kind": "active_checks",
                "classification": "mechanically_available",
                "moves": [_move_obj(board, m) for m in checks[:6]],
                "note": "Available check ≠ proven saving resource.",
            }
        )

    # Stalemate motifs (king has 0 escapes if we strip other moves — soft signal)
    if board.is_stalemate():
        resources.append({"kind": "stalemate", "classification": "mechanically_available", "note": "Position is already stalemate."})

    # Counter-promotion
    promos = [m for m in board.legal_moves if m.promotion is not None]
    if promos:
        resources.append(
            {
                "kind": "counter_promotion",
                "classification": "mechanically_available",
                "moves": [_move_obj(board, m) for m in promos[:4]],
            }
        )

    # Engine-supported defenses (sample)
    engine_defenses: list[dict] = []
    if not budget.exhausted:
        result = _search(pool, board, budget, multipv=min(3, budget.max_defenses), role="defense_multipv")
        if result and result.lines:
            for line in result.lines[: budget.max_defenses]:
                if not line.pv:
                    continue
                engine_defenses.append(
                    {
                        "kind": "engine_supported_defense",
                        "classification": "engine_supported",
                        "move": {"uci": line.pv[0].uci()},
                        "score": _score_wire(line),
                        "note": "Engine preference among defenses — not a proven drawing mechanism.",
                    }
                )
            resources.extend(engine_defenses)
            meta["sampled_defensive_responses"] = int(meta.get("sampled_defensive_responses") or 0) + len(engine_defenses)

    # Tablebase drawing moves when eligible
    tb = _tb_probe_safe(board, moves=None, meta=meta)
    tb_draws: list[dict] = []
    if tb and tb.get("probe_status") == "ok":
        root_wdl = (tb.get("raw_outcome") or {}).get("wdl")
        for mv in tb.get("moves") or []:
            # Preserve draw or improve to draw from losing
            rel = mv.get("relation_to_root")
            wdl = (mv.get("raw_outcome") or mv.get("outcome") or {}).get("wdl") if isinstance(mv.get("raw_outcome"), dict) else mv.get("wdl")
            if rel in {"preserves", "improves"} and (wdl == 0 or root_wdl == 0):
                tb_draws.append(
                    {
                        "kind": "tablebase_supported_drawing_move",
                        "classification": "tablebase_supported",
                        "uci": mv.get("uci"),
                        "relation_to_root": rel,
                        "position_fen": board.fen(),
                        "note": "Exact evidence for this position only; do not transfer backward through unproven sequences.",
                    }
                )
        if tb_draws:
            resources.append({"kind": "tablebase_drawing_resources", "items": tb_draws[:6], "root_wdl": root_wdl})

    # Pawn sacrifice / exchange candidates (captures that lose material)
    sac_samples = []
    bal0 = material_balance_cp(board)
    for m in list(board.legal_moves)[:40]:
        if not board.is_capture(m):
            continue
        b2 = board.copy(stack=False)
        b2.push(m)
        # From side-to-move perspective after move, crude: if we just gave material
        if abs(material_balance_cp(b2) - bal0) >= 100:
            sac_samples.append(_move_obj(board, m))
            if len(sac_samples) >= 3:
                break
    if sac_samples:
        resources.append(
            {
                "kind": "tactical_or_pawn_sacrifice_candidate",
                "classification": "candidate_practical_defense",
                "moves": sac_samples,
                "note": "Material-changing capture sample — not proven saving.",
            }
        )

    _ = color
    return {
        "resources": resources,
        "distinctions": [
            "mechanically_available ≠ candidate practical defense",
            "engine_supported ≠ proven drawing mechanism",
            "tablebase_supported applies only to the probed position/history",
            "sampled_defensive_continuation ≠ exhaustive",
        ],
        "tablebase_root": {
            "probe_status": (tb or {}).get("probe_status"),
            "wdl": ((tb or {}).get("raw_outcome") or {}).get("wdl") if tb else None,
            "fen": board.fen(),
        }
        if tb
        else None,
    }


def _fortress_package(board: chess.Board, pool: EnginePool, budget: SharedBudget, meta: dict) -> dict[str, Any]:
    """Fortress as investigation hypothesis — never an unconditional classifier."""
    structure = structure_snapshot(board)
    passed_w = [chess.square_name(s) for s in passed_pawns(board, chess.WHITE)]
    passed_b = [chess.square_name(s) for s in passed_pawns(board, chess.BLACK)]
    # Candidate breakthrough moves: pawn advances / sacrifices
    breakthroughs = []
    for m in board.legal_moves:
        p = board.piece_at(m.from_square)
        if p and p.piece_type == chess.PAWN:
            breakthroughs.append(_move_obj(board, m))
        if len(breakthroughs) >= 5:
            break

    engine = None
    if not budget.exhausted:
        result = _search(pool, board, budget, multipv=1, role="fortress_eval")
        if result and result.lines:
            engine = {
                "score": _score_wire(result.lines[0]),
                "depth": result.depth,
                "nodes": result.nodes,
                "note": "Stable or flat eval ≠ proof of fortress outside tablebase coverage.",
            }

    tb = _tb_probe_safe(board, meta=meta)
    tb_outcome = None
    if tb and tb.get("probe_status") == "ok":
        tb_outcome = {
            "wdl": (tb.get("raw_outcome") or {}).get("wdl"),
            "normalized": tb.get("normalized_outcome"),
            "fen": board.fen(),
            "note": "Exact outcome when eligible; otherwise fortress remains hypothetical.",
        }

    status = "unresolved"
    label = "suspected_fortress_or_blockade"
    if tb_outcome and tb_outcome.get("wdl") == 0:
        status = "tablebase_supported"
        label = "tablebase_theoretical_draw_eligible_position"
    elif engine and engine.get("score") and (
        engine["score"].get("type") == "cp" or engine["score"].get("value") is not None
    ):
        status = "unresolved"
        label = "fortress_like_setup_within_search_scope"

    return {
        "label": label,
        "investigation_status": status,
        "material_configuration": {
            "structure": structure,
            "balance_cp": material_balance_cp(board),
            "piece_count": _piece_count(board),
        },
        "pawn_restrictions": {"passed_white": passed_w, "passed_black": passed_b},
        "candidate_breakthroughs_sampled": breakthroughs,
        "engine_viability": engine,
        "tablebase": tb_outcome,
        "limitations": [
            "No unconditional fortress classifier.",
            "Limited mobility / flat eval / failed breakthrough samples do not prove a fortress.",
            "Do not claim a theoretical draw solely from a shallow engine search.",
        ],
        "terminology": "suspected fortress / fortress-like setup / no breakthrough established within investigated scope",
    }


def _transition_investigation(
    board: chess.Board,
    *,
    pool: EnginePool,
    budget: SharedBudget,
    candidate_move: str,
    comparison_move: str | None,
    meta: dict,
) -> dict[str, Any]:
    """Evaluate a proposed exchange/liquidation without treating the result as the current position."""
    move = parse_uci(candidate_move)
    if not is_legal(board, move):
        raise ContractError("invalid_request", f"{candidate_move} is not legal here")

    current = {
        "fen": board.fen(),
        "material_balance_cp": material_balance_cp(board),
        "structure": structure_snapshot(board),
        "label": "current_position",
    }

    # Whether opponent can decline: if move is not a capture/check forcing the trade,
    # and comparison exists, note non-forced nature.
    resulting = board.copy(stack=False)
    resulting.push(move)
    resulting_pkg = {
        "fen": resulting.fen(),
        "material_balance_cp": material_balance_cp(resulting),
        "structure": structure_snapshot(resulting),
        "label": "proposed_resulting_position",
        "note": "Assessed independently — not the actual current position.",
        "piece_count": _piece_count(resulting),
        "tablebase_eligible": _piece_count(resulting) <= 7,
    }

    # Opponent decline / alternative replies
    alternatives: list[dict] = []
    if board.is_capture(move) or board.gives_check(move):
        force_note = "Candidate is a capture or check; still may not force the intended liquidation sequence."
    else:
        force_note = "Opponent can decline the proposed exchange; resulting endgame is not guaranteed."
    # Sample alternative legal moves that are not the proposed trade reply context
    for m in list(board.legal_moves)[:20]:
        if m == move:
            continue
        if board.is_capture(m) or board.gives_check(m):
            alternatives.append(_move_obj(board, m))
        if len(alternatives) >= 4:
            break

    # After our move, if opponent can refuse a recapture
    opp_replies = list(resulting.legal_moves)
    decline_options = []
    if board.is_capture(move):
        # Recaptures onto the to-square
        recaptures = [m for m in opp_replies if m.to_square == move.to_square]
        non_recapture = [m for m in opp_replies if m.to_square != move.to_square]
        for m in non_recapture[:4]:
            decline_options.append(_move_obj(resulting, m))
        resulting_pkg["recapture_count_sampled"] = len(recaptures)
        resulting_pkg["opponent_can_decline_recapture"] = len(non_recapture) > 0

    # Recognition / technique on resulting position
    try:
        patterns_r = [p.to_wire() for p in recognize_patterns(resulting)[:5]]
    except Exception:  # noqa: BLE001
        patterns_r = []
    resulting_pkg["recognition_sample"] = patterns_r

    tb_result = None
    if resulting_pkg["tablebase_eligible"]:
        tb_result = _tb_probe_safe(resulting, meta=meta)
        if tb_result:
            resulting_pkg["tablebase"] = {
                "probe_status": tb_result.get("probe_status"),
                "wdl": (tb_result.get("raw_outcome") or {}).get("wdl"),
                "normalized": tb_result.get("normalized_outcome"),
                "fen": resulting.fen(),
                "note": (
                    "Tablebase evidence applies to this resulting position only. "
                    "A TB-winning descendant does not prove the root is winning or that the transition is forced."
                ),
            }

    # Engine compare candidate vs alternative
    engine_cmp = None
    if not budget.exhausted:
        r1 = _search(pool, board, budget, multipv=1, role="transition_candidate", root_moves=[move])
        scores = {"candidate": _score_wire(r1.lines[0]) if r1 and r1.lines else None}
        if comparison_move and not budget.exhausted:
            cm = parse_uci(comparison_move)
            if is_legal(board, cm):
                r2 = _search(pool, board, budget, multipv=1, role="transition_comparison", root_moves=[cm])
                scores["comparison"] = _score_wire(r2.lines[0]) if r2 and r2.lines else None
                scores["comparison_move"] = _move_obj(board, cm)
        engine_cmp = {"scores": scores, "note": "Engine comparison of first moves — not a forced-transition proof."}

    # Optional strategy compose for exchange objective (nested skill; tracks invocation)
    strategy_excerpt = None
    if not budget.exhausted:
        try:
            meta["skill_invocations"] = int(meta.get("skill_invocations") or 0) + 1
            # analyze_strategy creates its own budget — document as nested separate budget
            # (Phase 9 may unify). We still call it for relationship richness when cheap.
            strat = analyze_strategy(
                board,
                pool,
                objective="investigate_exchange",
                candidate_move=candidate_move,
                comparison_move=comparison_move,
            )
            strategy_excerpt = {
                "objective": strat.get("objective"),
                "plans": (strat.get("plans") or [])[:2],
                "notes": strat.get("notes"),
                "budget": strat.get("budget"),
                "nested_budget_note": (
                    "Nested analyze_strategy currently uses its own SharedBudget; "
                    "endgame investigation records the invocation. Full nested charging is a Phase 9 gap."
                ),
            }
            meta["nested_strategy_budget"] = strat.get("budget")
        except ContractError:
            strategy_excerpt = None
        except Exception as exc:  # noqa: BLE001
            strategy_excerpt = {"error": str(exc)[:160]}

    return {
        "current_position": current,
        "proposed_move": _move_obj(board, move),
        "proposed_sequence_note": force_note,
        "resulting_position": resulting_pkg,
        "alternative_continuations": alternatives,
        "opponent_decline_options_sampled": decline_options,
        "transition_guaranteed": False,
        "engine_comparison": engine_cmp,
        "strategy_excerpt": strategy_excerpt,
        "relationship_diff": relationship_diff(board, resulting, focus={move.from_square, move.to_square}),
        "limitations": [
            "Never evaluate the hypothetical resulting position as the actual current position.",
            "Do not transfer tablebase outcome evidence backward through an unproven sequence.",
            "Sampled decline options are not exhaustive.",
        ],
    }


def analyze_endgame(
    board: chess.Board,
    pool: EnginePool,
    *,
    objective: str = "assess_conversion",
    candidate_move: str | None = None,
    comparison_move: str | None = None,
    technique_id: str | None = None,
    strategic_hypothesis: str | None = None,
    include_tablebase: bool = True,
) -> dict:
    if objective not in OBJECTIVES:
        raise ContractError("invalid_request", f"unknown objective {objective!r}; choose from {sorted(OBJECTIVES)}")
    if board.is_game_over():
        raise ContractError("invalid_request", "Cannot investigate endgame: the game is over.")

    t0 = time.perf_counter()
    budget = _budget()
    meta: dict[str, Any] = {
        "skill_invocations": 0,
        "tablebase_probes": 0,
        "sampled_defensive_responses": 0,
        "hypothesis_count": 0,
        "candidate_count": 0,
        "cache_hints": [],
    }
    notes = [
        "LLM controls investigation goals; Core/engine/TB supply chess evidence.",
        "Engine approval ≠ proof of the proposed strategic mechanism.",
        "Exact tablebase results are bound to position + history; do not transfer through unproven sequences.",
        "No universal numerical conversion score.",
    ]
    limitations: list[str] = []
    unresolved: list[str] = []

    roles = assign_roles(board)
    bundle = recognize_endgame(board).to_wire()
    patterns = [p.to_wire() for p in recognize_patterns(board)[:8]]
    structure = structure_snapshot(board)

    hypotheses: list[dict] = []
    plans: list[dict] = []
    defensive = None
    fortress = None
    transition = None
    milestones = None
    tablebase_root = None
    support_status = "unresolved"
    competing: list[dict] = []

    # Root TB when eligible and requested
    if include_tablebase and _piece_count(board) <= 7:
        tablebase_root = _tb_probe_safe(board, meta=meta)
        if tablebase_root and tablebase_root.get("probe_status") == "ok":
            notes.append("Root tablebase evidence available; theoretical outcome channel precedes engine narration for WDL propositions.")

    # Technique milestone resolution
    if objective == "resolve_technique_milestone" or technique_id:
        tid = technique_id or _infer_technique_id(patterns)
        if tid:
            progress = assess_technique_progress(board, tid)
            milestones = progress.to_wire()
            unknown = [m for m in progress.milestones if m.status == "unknown"]
            pending = [m for m in progress.milestones if m.status == "pending"]
            if unknown:
                unresolved.append(f"Unresolved milestones: {[u.subgoal_id for u in unknown]}")
            if not unknown and pending:
                support_status = "supported_in_scope"
            meta["technique_id"] = tid

    if objective in {
        "assess_conversion",
        "investigate_conversion_plan",
        "compare_conversion_plans",
        "explain_endgame_decision",
    }:
        hypotheses = _generate_conversion_hypotheses(board, roles, bundle, budget)
        meta["hypothesis_count"] = len(hypotheses)

        # Attach candidate maneuvers for top hypotheses
        cand_moves = _sample_candidate_moves(board, "conversion", limit=budget.max_candidates)
        meta["candidate_count"] = len(cand_moves)
        hyp_text = strategic_hypothesis or (hypotheses[0]["strategic_objective"] if hypotheses else "conversion")

        if objective == "assess_conversion":
            for mv in cand_moves[:2]:
                if budget.exhausted:
                    break
                plans.append(
                    _investigate_plan_move(
                        board, mv, pool=pool, budget=budget, objective="assess_conversion", hypothesis=hyp_text, meta=meta
                    )
                )
            support_status = "supported_in_scope" if plans else "unresolved"

        if objective == "investigate_conversion_plan":
            if not candidate_move:
                raise ContractError("invalid_request", "investigate_conversion_plan requires candidate_move")
            mv = parse_uci(candidate_move)
            if not is_legal(board, mv):
                raise ContractError("invalid_request", f"{candidate_move} is not legal here")
            plans.append(
                _investigate_plan_move(
                    board, mv, pool=pool, budget=budget, objective="investigate_conversion_plan", hypothesis=hyp_text, meta=meta
                )
            )
            support_status = plans[0].get("investigation_status", "unresolved")

        if objective == "compare_conversion_plans":
            moves_to_compare: list[chess.Move] = []
            if candidate_move:
                m1 = parse_uci(candidate_move)
                if not is_legal(board, m1):
                    raise ContractError("invalid_request", f"{candidate_move} is not legal here")
                moves_to_compare.append(m1)
            if comparison_move:
                m2 = parse_uci(comparison_move)
                if not is_legal(board, m2):
                    raise ContractError("invalid_request", f"{comparison_move} is not legal here")
                moves_to_compare.append(m2)
            if len(moves_to_compare) < 2:
                # Fall back to top sampled candidates
                for mv in cand_moves:
                    if mv not in moves_to_compare:
                        moves_to_compare.append(mv)
                    if len(moves_to_compare) >= 2:
                        break
            labels = [h["strategic_objective"] for h in hypotheses[:2]] or ["plan_a", "plan_b"]
            for i, mv in enumerate(moves_to_compare[:2]):
                if budget.exhausted:
                    break
                plans.append(
                    _investigate_plan_move(
                        board,
                        mv,
                        pool=pool,
                        budget=budget,
                        objective=labels[i] if i < len(labels) else f"plan_{i}",
                        hypothesis=strategic_hypothesis or labels[i] if i < len(labels) else "compare",
                        meta=meta,
                    )
                )
            competing = [
                {
                    "contrast": "Trade-offs use contrastive evidence, not a universal weighted endgame score.",
                    "plan_a": plans[0]["move"] if plans else None,
                    "plan_b": plans[1]["move"] if len(plans) > 1 else None,
                    "hypotheses": [h["strategic_objective"] for h in hypotheses[:3]],
                    "note": "Multiple viable approaches may exist; do not claim a unique correct plan without distinguishing evidence.",
                }
            ]
            support_status = "supported_in_scope" if len(plans) >= 2 else "unresolved"

        if objective == "explain_endgame_decision":
            if candidate_move:
                mv = parse_uci(candidate_move)
                if not is_legal(board, mv):
                    raise ContractError("invalid_request", f"{candidate_move} is not legal here")
                plans.append(
                    _investigate_plan_move(
                        board, mv, pool=pool, budget=budget, objective="explain_endgame_decision", hypothesis=hyp_text, meta=meta
                    )
                )
            else:
                for mv in cand_moves[:1]:
                    plans.append(
                        _investigate_plan_move(
                            board, mv, pool=pool, budget=budget, objective="explain_endgame_decision", hypothesis=hyp_text, meta=meta
                        )
                    )
            support_status = "supported_in_scope" if plans else "unresolved"

    if objective in {"investigate_defensive_resources", "investigate_drawing_mechanism"}:
        defensive = _defensive_resources(board, pool, budget, meta)
        if objective == "investigate_drawing_mechanism" and defensive.get("tablebase_root") and (defensive["tablebase_root"] or {}).get("wdl") == 0:
            support_status = "tablebase_supported"
        elif defensive.get("resources"):
            support_status = "supported_in_scope"
        else:
            support_status = "unresolved"
            unresolved.append("No drawing mechanism established within investigated scope; practical defense guidance only.")

    if objective == "investigate_fortress_hypothesis":
        fortress = _fortress_package(board, pool, budget, meta)
        support_status = fortress.get("investigation_status", "unresolved")

    if objective in {"evaluate_exchange", "compare_liquidation", "investigate_transition"}:
        if not candidate_move:
            raise ContractError("invalid_request", f"{objective} requires candidate_move (UCI)")
        transition = _transition_investigation(
            board,
            pool=pool,
            budget=budget,
            candidate_move=candidate_move,
            comparison_move=comparison_move,
            meta=meta,
        )
        # Stopping: TB on resulting may resolve theoretical question about the descendant only
        tb_desc = (transition.get("resulting_position") or {}).get("tablebase")
        if tb_desc and tb_desc.get("wdl") is not None:
            support_status = "supported_in_scope"
            notes.append("Resulting-position tablebase resolved for the descendant only — not transferred to root.")
        else:
            support_status = "supported_in_scope" if transition else "unresolved"

    # Optional promotion-race geometry when pawns exist
    race = None
    roles_att = roles.attacker
    if roles_att is not None:
        pawns = list(board.pieces(chess.PAWN, roles_att))
        dk = board.king(roles.defender) if roles.defender is not None else board.king(not roles_att)
        if pawns and dk is not None:
            race = promotion_race_tempi(pawns[0], roles_att, dk, side_to_move=board.turn)
            race["note"] = "Static race geometry ≠ who wins the race."

    # Sufficiency / early stop notes
    if tablebase_root and tablebase_root.get("probe_status") == "ok" and objective in {
        "explain_endgame_decision",
        "assess_conversion",
    }:
        notes.append("Exact tablebase root evidence may already resolve theoretical outcome questions; avoid redundant child probes.")

    if budget.exhausted:
        limitations.append("Shared engine-call budget exhausted during investigation.")
        unresolved.append("Further candidate/defense investigation blocked by budget.")

    elapsed_ms = int((time.perf_counter() - t0) * 1000)
    meta["deterministic_investigation_ms"] = elapsed_ms
    meta["engine_searches"] = budget.engine_calls
    meta["engine_nodes_used"] = budget.nodes_used

    return {
        "objective": objective,
        "position": wire.position(board),
        "status": wire.status(game_status(board)),
        "endgame_configuration": {
            "recognition_bundle": bundle,
            "patterns": patterns,
            "structure": structure,
            "promotion_race_geometry": race,
            "piece_count": _piece_count(board),
        },
        "applicable_concepts": _concepts_from_patterns(patterns),
        "hypotheses": hypotheses,
        "plans": plans,
        "competing_objectives": competing,
        "milestones": milestones,
        "defensive_resources": defensive,
        "fortress_hypothesis": fortress,
        "transition": transition,
        "tablebase_evidence": {
            "root": {
                "probe_status": (tablebase_root or {}).get("probe_status"),
                "wdl": ((tablebase_root or {}).get("raw_outcome") or {}).get("wdl"),
                "normalized": (tablebase_root or {}).get("normalized_outcome"),
                "fen": board.fen(),
                "completeness": (tablebase_root or {}).get("completeness"),
            }
            if tablebase_root
            else None,
            "note": "Absent when unavailable/disabled; never fabricated.",
        },
        "engine_viability_summary": {
            "searches": budget.as_wire(),
            "note": "Engine-supported viability is not mechanical verification of strategy.",
        },
        "support_status": support_status,
        "disconfirming_observations": _collect_disconfirming(hypotheses, plans, defensive, fortress),
        "unresolved_questions": unresolved,
        "budget": budget.as_wire(),
        "computational": meta,
        "provenance": {
            "skill": "endgame_investigation",
            "phase": "8D",
            "composes": [
                "recognition_bundle",
                "technique_progress",
                "shared_budget_stockfish",
                "optional_tablebase_probe",
                "optional_nested_analyze_strategy",
                "relationship_diff",
            ],
        },
        "search_scope_limitations": limitations
        + [
            "Investigation is bounded by SharedBudget; not exhaustive theory.",
            "Outside tablebase coverage, outcomes remain estimated or unresolved.",
        ],
        "notes": notes,
        "semantics": {
            "evidence_levels": list(EVIDENCE_LEVELS),
            "channels": [
                "theoretical_outcome",
                "actual_game_clock",
                "engine_move_quality",
                "technique_alignment",
                "practical_pedagogy",
            ],
            "fortress": "hypothesis_only",
            "transition": "resulting_position_independent",
        },
    }


def _infer_technique_id(patterns: list[dict]) -> str | None:
    for p in patterns:
        pid = (p.get("pattern_id") or "").lower()
        if "lucena" in pid:
            return "lucena"
        if "philidor" in pid:
            return "philidor"
        if "wrong_bishop" in pid:
            return "wrong_bishop_rook_pawn"
        if "opposition" in pid:
            return "opposition"
    return None


def _concepts_from_patterns(patterns: list[dict]) -> list[str]:
    out = []
    for p in patterns:
        if p.get("tier") in {"exact_canonical", "verified_pattern", "related_geometry"}:
            out.append(p.get("pattern_id") or p.get("title") or "pattern")
    return out[:8]


def _collect_disconfirming(hypotheses, plans, defensive, fortress) -> list[str]:
    out: list[str] = []
    for h in hypotheses or []:
        out.extend(h.get("disconfirming_observations") or [])
    for p in plans or []:
        for lim in p.get("limitations") or []:
            out.append(lim)
    if fortress:
        out.extend(fortress.get("limitations") or [])
    if defensive:
        out.append("Defensive resources listed are scoped samples, not exhaustive.")
    # unique preserve order
    seen = set()
    uniq = []
    for x in out:
        if x not in seen:
            seen.add(x)
            uniq.append(x)
    return uniq[:12]
