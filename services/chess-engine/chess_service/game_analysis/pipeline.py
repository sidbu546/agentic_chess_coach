"""Two-stage full-game analysis pipeline (bounded EnginePool searches)."""
from __future__ import annotations

import logging
import threading
import time
from typing import Any, Callable

import chess

from .. import SCHEMA_VERSION
from ..engine.pool import EnginePool
from ..engine.search import analyse, compare_at_root, line_for_move
from ..engine.types import EngineTimeout, EngineUnavailable, LimitSpec, SearchResult
from ..handlers.scoring import candidate_from_line
from ..rules.board import build_board
from .classify import classify_game
from .config import AnalysisConfig
from .document import GamePly, ValidatedGameDocument
from .evidence import (
    CandidateEvidence,
    GameAnalysisResult,
    PlayedMoveAssessment,
    PlyEvidence,
)
from .methodology import BAND_INACCURACY_MAX, BAND_MISTAKE_MAX, EPSILON, METHODOLOGY_VERSION
from .report import build_game_review_report
from .signals import collect_signals, rank_critical_moments

log = logging.getLogger("chess_service.game_analysis.pipeline")

ProgressCb = Callable[[dict[str, Any]], None]


def _score_wire(line) -> dict[str, Any] | None:
    if line is None:
        return None
    return line.score_white


def _cp_loss(best, played) -> int | None:
    """White-POV cp difference best−played for the side to move is handled by signed scores.

    Both scores are white POV. Loss for the mover: if White to move, best_cp - played_cp;
    if Black to move, played_cp - best_cp. Mate scores are not converted to cp.
    """
    if best is None or played is None:
        return None
    if best.get("type") != "cp" or played.get("type") != "cp":
        return None
    return abs(int(best["value"]) - int(played["value"]))


def _candidates(board: chess.Board, result: SearchResult) -> list[CandidateEvidence]:
    out: list[CandidateEvidence] = []
    for line in result.lines:
        if not line.pv:
            continue
        wired = candidate_from_line(board, line)
        move = wired["move"]
        out.append(
            CandidateEvidence(
                rank=int(wired["rank"]),
                uci=move["uci"],
                san=move["san"],
                score=wired["score"],
                depth=int(wired.get("depth") or result.depth),
                pv_uci=[m["uci"] for m in wired.get("pv") or []],
                pv_san=[m["san"] for m in wired.get("pv") or []],
            )
        )
    return out


def _assess_played(
    board: chess.Board,
    played_uci: str | None,
    played_san: str | None,
    result: SearchResult,
    pool: EnginePool,
    limit: LimitSpec,
    cancel: threading.Event,
) -> tuple[PlayedMoveAssessment | None, SearchResult | None, list[str]]:
    limitations: list[str] = []
    if not played_uci:
        return None, None, limitations
    if board.is_game_over():
        return (
            PlayedMoveAssessment(
                kind="terminal",
                played_uci=played_uci,
                played_san=played_san,
                note="Position is terminal; no move assessment.",
            ),
            None,
            limitations,
        )
    found = line_for_move(result, played_uci)
    best = result.lines[0] if result.lines else None
    best_uci = best.pv[0].uci() if best and best.pv else None
    best_san = board.san(best.pv[0]) if best and best.pv else None
    if found is not None:
        best_score = _score_wire(best)
        played_score = _score_wire(found)
        return (
            PlayedMoveAssessment(
                kind="multipv_rank",
                played_uci=played_uci,
                played_san=played_san,
                best_uci=best_uci,
                best_san=best_san,
                played_score=played_score,
                best_score=best_score,
                cp_loss_estimate=_cp_loss(best_score, played_score),
                note=f"Played move MultiPV rank {found.rank}",
            ),
            None,
            limitations,
        )

    # Compatible comparison: discovery already done; restrict root to best ∪ played.
    if cancel.is_set():
        limitations.append("cancelled before root-restricted played-move search")
        return (
            PlayedMoveAssessment(
                kind="unavailable",
                played_uci=played_uci,
                played_san=played_san,
                note="Cancelled before restricted-root comparison.",
            ),
            None,
            limitations,
        )
    try:
        _discovery, restricted = compare_at_root(pool, board, [played_uci], {"depth": limit.depth, "multipv": 2})
    except (EngineTimeout, EngineUnavailable) as exc:
        limitations.append(f"restricted-root search failed: {exc}")
        return (
            PlayedMoveAssessment(
                kind="missing_incompatible",
                played_uci=played_uci,
                played_san=played_san,
                best_uci=best_uci,
                best_san=best_san,
                best_score=_score_wire(best),
                note="Played move absent from MultiPV; restricted-root comparison failed.",
            ),
            None,
            limitations,
        )
    played_line = line_for_move(restricted, played_uci)
    best_line = restricted.lines[0] if restricted.lines else best
    best_score = _score_wire(best_line)
    played_score = _score_wire(played_line)
    return (
        PlayedMoveAssessment(
            kind="root_restricted",
            played_uci=played_uci,
            played_san=played_san,
            best_uci=best_line.pv[0].uci() if best_line and best_line.pv else best_uci,
            best_san=board.san(best_line.pv[0]) if best_line and best_line.pv else best_san,
            played_score=played_score,
            best_score=best_score,
            cp_loss_estimate=_cp_loss(best_score, played_score),
            note="Played move absent from MultiPV; compared via root-restricted search.",
        ),
        restricted,
        limitations,
    )


def _cheap_opening(board: chess.Board, *, played_uci: str | None = None) -> dict[str, Any] | None:
    """Inexpensive catalog identity + played-move edge check — no LLM."""
    try:
        from ..openings.graph import get_graph
        from ..openings.identity import identify_opening
        from ..openings.keys import position_key as opening_position_key
    except Exception:
        return None
    try:
        # History-aware when we have a move stack: convert to SAN for identify_opening.
        sans: list[str] | None = None
        if board.move_stack:
            tmp = board.root().copy(stack=False)
            sans = []
            for mv in board.move_stack:
                sans.append(tmp.san(mv))
                tmp.push(mv)
            state = identify_opening(sans=sans)
        else:
            state = identify_opening(fen=board.fen())
        exact = getattr(state, "exact_identities", None) or []
        coverage = getattr(state, "coverage", None)
        name = exact[0].name if exact else None
        eco = exact[0].eco if exact else None
        transition = None
        if coverage is not None:
            kind = getattr(coverage, "kind", None)
            if kind in ("outside_catalog_coverage", "recorded_continuation_available"):
                transition = kind
        played_is_catalog_edge = False
        catalog_edge_san = None
        if played_uci:
            try:
                graph = get_graph()
                key = opening_position_key(board)
                for edge in graph.catalog_children(key):
                    if edge.uci == played_uci:
                        played_is_catalog_edge = True
                        catalog_edge_san = edge.san
                        break
            except Exception:
                pass
        return {
            "name": name,
            "eco": eco,
            "coverage_kind": getattr(coverage, "kind", None) if coverage else None,
            "transition": transition,
            "represented": bool(getattr(coverage, "represented", False)) if coverage else False,
            "played_is_catalog_edge": played_is_catalog_edge,
            "catalog_edge_san": catalog_edge_san,
        }
    except Exception:
        return None


def _cheap_endgame(board: chess.Board) -> dict[str, Any] | None:
    """Local recognition only — no remote tablebase probes."""
    try:
        from ..endgames.recognition.bundle import recognize_endgame
    except Exception:
        return None
    try:
        bundle = recognize_endgame(board)
        piece_count = getattr(getattr(bundle, "signature", None), "piece_count", 32)
        patterns = getattr(bundle, "patterns", []) or []
        # Middlegames are not endgame transitions.
        entered = piece_count <= 10 or bool(patterns)
        if not entered:
            return {"entered": False, "piece_count": piece_count}
        return {
            "entered": True,
            "piece_count": piece_count,
            "patterns": [
                getattr(p, "pattern_id", None) or getattr(p, "name", None) or str(p)
                for p in patterns[:4]
            ],
        }
    except Exception:
        return None


def _board_for_ply(parent: GamePly) -> chess.Board:
    """History-preserving board for engine/cache identity (repetition-safe).

    Bare ``chess.Board(fen)`` drops quiet history after the last irreversible
    move and can incorrectly merge or miss repetition-sensitive outcomes.
    """
    pref = parent.position_after
    return build_board(pref.get("start_fen"), pref.get("moves") or [])


def _analyze_parent(
    *,
    doc: ValidatedGameDocument,
    parent: GamePly,
    child: GamePly | None,
    pool: EnginePool,
    config: AnalysisConfig,
    stage: str,
    depth: int,
    multipv: int,
    cancel: threading.Event,
    search_count: list[int],
    nodes_total: list[int],
) -> PlyEvidence:
    board = _board_for_ply(parent)
    # Parent row stores the position BEFORE the child move; played move is child's move.
    played_uci = child.move_uci if child else None
    played_san = child.move_san if child else None
    limitations: list[str] = []
    engine = pool.engine_id.as_wire() if pool.engine_id else None

    if board.is_game_over() or cancel.is_set():
        return PlyEvidence(
            ply=parent.ply,
            node_id=parent.node_id,
            position_key=parent.position_key_after,
            position=parent.position_after,
            fen=parent.fen_after,
            side_to_move="black" if board.turn == chess.BLACK else "white",
            played_move_uci=played_uci,
            played_move_san=played_san,
            is_actual_game_move=bool(child and child.is_actual_game_move),
            evaluation=None,
            candidates=[],
            played_assessment=PlayedMoveAssessment(
                kind="terminal" if board.is_game_over() else "unavailable",
                played_uci=played_uci,
                played_san=played_san,
            ),
            search={"depth": 0, "multipv": multipv, "stage": stage, "nodes": 0, "time_ms": 0},
            stage=stage,
            completeness="complete" if board.is_game_over() else "incomplete",
            provenance={"engine": engine, "config_id": config.config_id},
            limitations=["cancelled"] if cancel.is_set() and not board.is_game_over() else [],
        )

    limit = LimitSpec(depth=depth, name=f"game_analysis_{stage}")
    try:
        result = analyse(pool, board, {"depth": depth, "multipv": multipv}, multipv=multipv)
        search_count[0] += 1
        nodes_total[0] += int(result.nodes or 0)
    except (EngineTimeout, EngineUnavailable) as exc:
        limitations.append(str(exc))
        return PlyEvidence(
            ply=parent.ply,
            node_id=parent.node_id,
            position_key=parent.position_key_after,
            position=parent.position_after,
            fen=parent.fen_after,
            side_to_move="black" if board.turn == chess.BLACK else "white",
            played_move_uci=played_uci,
            played_move_san=played_san,
            is_actual_game_move=bool(child and child.is_actual_game_move),
            evaluation=None,
            candidates=[],
            played_assessment=None,
            search={"depth": depth, "multipv": multipv, "stage": stage, "error": str(exc)},
            stage=stage,
            completeness="failed",
            provenance={"engine": engine, "config_id": config.config_id},
            limitations=limitations,
        )

    cands = _candidates(board, result)
    assessment, _extra, more_lim = _assess_played(
        board, played_uci, played_san, result, pool, limit, cancel
    )
    limitations.extend(more_lim)
    if _extra is not None:
        search_count[0] += 1
        nodes_total[0] += int(_extra.nodes or 0)

    opening = _cheap_opening(board, played_uci=played_uci) if config.include_opening_context else None
    endgame = _cheap_endgame(board) if config.include_endgame_context else None

    top = cands[0].score if cands else None
    return PlyEvidence(
        ply=parent.ply,
        node_id=parent.node_id,
        position_key=parent.position_key_after,
        position=parent.position_after,
        fen=parent.fen_after,
        side_to_move="black" if board.turn == chess.BLACK else "white",
        played_move_uci=played_uci,
        played_move_san=played_san,
        is_actual_game_move=bool(child and child.is_actual_game_move),
        evaluation=top,
        candidates=cands,
        played_assessment=assessment,
        search={
            "depth": result.depth,
            "multipv": multipv,
            "stage": stage,
            "nodes": result.nodes,
            "time_ms": result.time_ms,
            "from_cache": result.from_cache,
            "truncated": result.truncated,
            "stable": result.stable,
            "limit": limit.describe(),
        },
        opening=opening,
        endgame=endgame,
        stage=stage,
        completeness="complete" if not result.truncated else "partial",
        provenance={
            "engine": result.engine.as_wire(),
            "config_id": config.config_id,
            "search_id": result.id,
        },
        limitations=limitations,
    )


def _needs_deepen(ev: PlyEvidence, config: AnalysisConfig) -> bool:
    pa = ev.played_assessment
    if pa is None:
        return False
    if config.deepen_if_played_missing and pa.kind == "root_restricted":
        return True
    if pa.cp_loss_estimate is not None and pa.cp_loss_estimate >= config.deepen_cp_threshold:
        return True
    if pa.best_score and pa.best_score.get("type") == "mate":
        return True
    if pa.played_score and pa.played_score.get("type") == "mate":
        return True
    return False


def _classification_deepen_candidates(plies: dict[int, PlyEvidence], doc: ValidatedGameDocument) -> list[int]:
    """Stage B screening: uncertain ordinary / exceptional candidates needing deeper search."""
    from .classify import _gap_from_assessment
    from .sacrifice import screen_sacrifice

    out: list[int] = []
    prev = None
    for ply in sorted(plies):
        ev = plies[ply]
        gap, kind, unc = _gap_from_assessment(ev)
        if gap is None:
            continue
        # Near meaningful boundaries.
        near_boundary = any(
            abs(gap - b) <= 0.015
            for b in (BAND_INACCURACY_MAX, BAND_MISTAKE_MAX, EPSILON, 0.02, 0.05, 0.20)
        )
        if near_boundary or unc:
            out.append(ply)
            prev = ev
            continue
        # Sacrifice screen on material-changing SANs.
        if ev.played_move_uci and ("x" in (ev.played_move_san or "") or gap <= EPSILON):
            try:
                parent = doc.plies[ply]
                board = _board_for_ply(parent)
                move = chess.Move.from_uci(ev.played_move_uci)
                pa = ev.played_assessment
                sac = screen_sacrifice(
                    board,
                    move,
                    played_score=pa.played_score if pa else None,
                    best_score=pa.best_score if pa else None,
                )
                if sac.get("candidate"):
                    out.append(ply)
            except Exception:
                pass
        # Potential miss after opponent error.
        if prev is not None:
            pg, _, _ = _gap_from_assessment(prev)
            if pg is not None and pg >= 0.10 and gap is not None and gap >= 0.10:
                out.append(ply)
        prev = ev
    # Dedup preserve order
    seen: set[int] = set()
    uniq: list[int] = []
    for p in out:
        if p not in seen:
            seen.add(p)
            uniq.append(p)
    return uniq


def run_pipeline(
    doc: ValidatedGameDocument,
    pool: EnginePool,
    config: AnalysisConfig,
    *,
    cancel: threading.Event | None = None,
    on_progress: ProgressCb | None = None,
) -> GameAnalysisResult:
    cancel = cancel or threading.Event()
    started = time.monotonic()
    search_count = [0]
    nodes_total = [0]
    plies: dict[int, PlyEvidence] = {}

    # Analyze each parent position that has a following played move, plus terminal leaf.
    parents = doc.plies[:-1] if len(doc.plies) > 1 else doc.plies
    order = list(range(len(parents)))
    if config.search_order == "reverse":
        order.reverse()

    stage1_t0 = time.monotonic()
    for idx, pi in enumerate(order):
        if cancel.is_set():
            break
        parent = parents[pi]
        child = doc.plies[pi + 1] if pi + 1 < len(doc.plies) else None
        ev = _analyze_parent(
            doc=doc,
            parent=parent,
            child=child,
            pool=pool,
            config=config,
            stage="stage1",
            depth=config.stage1_depth,
            multipv=config.stage1_multipv,
            cancel=cancel,
            search_count=search_count,
            nodes_total=nodes_total,
        )
        plies[ev.ply] = ev
        if on_progress:
            on_progress(
                {
                    "stage": "stage1",
                    "positions_analyzed": len(plies),
                    "total_positions": len(parents),
                    "current_ply": ev.ply,
                    "searches": search_count[0],
                    "cancelled": cancel.is_set(),
                }
            )
        # Yield between units so coach FIFO requests can interleave.
        time.sleep(0)

    stage1_ms = int((time.monotonic() - stage1_t0) * 1000)

    # Stage 2: selective deepen.
    deepen_idxs = [p for p in sorted(plies) if _needs_deepen(plies[p], config)]
    if config.search_order == "reverse":
        deepen_idxs.reverse()
    deepen_idxs = deepen_idxs[: config.stage2_max_positions]

    stage2_t0 = time.monotonic()
    for j, ply in enumerate(deepen_idxs):
        if cancel.is_set():
            break
        parent = doc.plies[ply]
        child = doc.plies[ply + 1] if ply + 1 < len(doc.plies) else None
        ev = _analyze_parent(
            doc=doc,
            parent=parent,
            child=child,
            pool=pool,
            config=config,
            stage="stage2",
            depth=config.stage2_depth,
            multipv=config.stage2_multipv,
            cancel=cancel,
            search_count=search_count,
            nodes_total=nodes_total,
        )
        plies[ply] = ev
        if on_progress:
            on_progress(
                {
                    "stage": "stage2",
                    "positions_analyzed": len(plies),
                    "total_positions": len(parents),
                    "deepened": j + 1,
                    "deepen_total": len(deepen_idxs),
                    "current_ply": ply,
                    "searches": search_count[0],
                    "cancelled": cancel.is_set(),
                }
            )
        time.sleep(0)
    stage2_ms = int((time.monotonic() - stage2_t0) * 1000)

    # Stage B/C — classification screening + selective deepen for exceptional candidates.
    stage_c_t0 = time.monotonic()
    class_candidates = _classification_deepen_candidates(plies, doc)
    # Avoid re-searching plies already deepened in stage 2; cap extras.
    already = set(deepen_idxs)
    class_deepen = [p for p in class_candidates if p not in already][: max(0, config.stage2_max_positions)]
    for j, ply in enumerate(class_deepen):
        if cancel.is_set():
            break
        parent = doc.plies[ply]
        child = doc.plies[ply + 1] if ply + 1 < len(doc.plies) else None
        ev = _analyze_parent(
            doc=doc,
            parent=parent,
            child=child,
            pool=pool,
            config=config,
            stage="stage_c_class",
            depth=config.stage2_depth,
            multipv=max(config.stage2_multipv, 3),
            cancel=cancel,
            search_count=search_count,
            nodes_total=nodes_total,
        )
        plies[ply] = ev
        if on_progress:
            on_progress(
                {
                    "stage": "stage_c_class",
                    "positions_analyzed": len(plies),
                    "total_positions": len(parents),
                    "class_deepened": j + 1,
                    "class_deepen_total": len(class_deepen),
                    "current_ply": ply,
                    "searches": search_count[0],
                    "cancelled": cancel.is_set(),
                }
            )
        time.sleep(0)
    stage_c_ms = int((time.monotonic() - stage_c_t0) * 1000)

    # Signals after analysis stages.
    prev = None
    for ply in sorted(plies):
        ev = plies[ply]
        ev.critical_signals = collect_signals(ev, prev=prev, deepen_cp=config.deepen_cp_threshold)
        prev = ev
    moments = rank_critical_moments(plies)

    # Stage D/E — deterministic classification + report (no LLM).
    stage_de_t0 = time.monotonic()
    boards = {ply: _board_for_ply(doc.plies[ply]) for ply in plies if ply < len(doc.plies)}
    classifications = classify_game(plies, boards=boards)
    review_report = build_game_review_report(
        GameAnalysisResult(
            schema_version=SCHEMA_VERSION,
            game_id=doc.game_id,
            revision_id=doc.revision_id,
            branch_id=doc.branch_id,
            config_id=config.config_id,
            config=config.as_dict(),
            engine=pool.engine_id.as_wire() if pool.engine_id else None,
            status="complete",
            plies=plies,
            critical_moments=moments,
            diagnostics={},
        ),
        doc,
        classifications=classifications,
    )
    stage_de_ms = int((time.monotonic() - stage_de_t0) * 1000)
    if on_progress:
        on_progress(
            {
                "stage": "report",
                "positions_analyzed": len(plies),
                "total_positions": len(parents),
                "searches": search_count[0],
                "cancelled": cancel.is_set(),
            }
        )

    status: Any = "complete"
    if cancel.is_set():
        status = "partial"
    elif any(p.completeness == "failed" for p in plies.values()):
        status = "partial"
    elif len(plies) < len(parents):
        status = "incomplete"

    brilliant_n = sum(1 for c in classifications.values() if c.primary == "brilliant")
    great_n = sum(1 for c in classifications.values() if c.primary == "great")
    miss_n = sum(1 for c in classifications.values() if c.primary == "miss")

    return GameAnalysisResult(
        schema_version=SCHEMA_VERSION,
        game_id=doc.game_id,
        revision_id=doc.revision_id,
        branch_id=doc.branch_id,
        config_id=config.config_id,
        config=config.as_dict(),
        engine=pool.engine_id.as_wire() if pool.engine_id else None,
        status=status,
        plies=plies,
        critical_moments=moments,
        review_report=review_report,
        diagnostics={
            "move_count": doc.move_count(),
            "positions_targeted": len(parents),
            "positions_analyzed": len(plies),
            "search_count": search_count[0],
            "nodes_total": nodes_total[0],
            "stage1_ms": stage1_ms,
            "stage2_ms": stage2_ms,
            "stage_c_ms": stage_c_ms,
            "stage_de_ms": stage_de_ms,
            "elapsed_ms": int((time.monotonic() - started) * 1000),
            "search_order": config.search_order,
            "deepened_plies": deepen_idxs,
            "class_deepen_plies": class_deepen,
            "class_candidates_screened": len(class_candidates),
            "brilliant_count": brilliant_n,
            "great_count": great_n,
            "miss_count": miss_n,
            "methodology_version": METHODOLOGY_VERSION,
            "cancelled": cancel.is_set(),
            "cache_hits": getattr(pool.cache, "hits", None),
            "cache_misses": getattr(pool.cache, "misses", None),
            "engine_threads": pool.threads,
            "engine_hash_mb": pool.hash_mb,
            "tt_reuse": "pool_worker_persistent",
            "persistence": "in_memory_job_store_lost_on_restart",
            "history_board": "build_board_full_stack",
        },
    )
