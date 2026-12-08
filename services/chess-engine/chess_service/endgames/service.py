"""Assemble tablebase probe responses and outcome-preserving move evidence."""
from __future__ import annotations

import os
import time
from dataclasses import dataclass
from typing import Any

import chess

from ..rules.board import IllegalHistoryMove, InvalidFen, build_board
from ..rules.status import game_status
from .budget import ProbeBudget
from .cache import GLOBAL_TB_CACHE
from .eligibility import DEFAULT_LOCAL_PIECE_LIMIT, MAX_SYZYGY_PIECES, assess_eligibility, material_key
from .providers.local_syzygy import LocalSyzygyProvider
from .providers.remote_lichess import RemoteLichessProvider
from .types import (
    Completeness,
    MoveEvidence,
    MoveRelation,
    NormalizedOutcome,
    RawOutcome,
    negate_wdl,
    wdl_to_outcome_class,
)


@dataclass(frozen=True)
class TablebaseSettings:
    syzygy_path: str | None
    local_piece_limit: int
    remote_enabled: bool
    remote_timeout_s: float
    max_probes: int
    max_child_probes: int
    cache_size: int

    @classmethod
    def from_env(cls) -> "TablebaseSettings":
        path = os.environ.get("CHESS_SYZYGY_PATH", "").strip() or None
        remote = os.environ.get("CHESS_TABLEBASE_REMOTE", "0") not in ("0", "false", "False", "no", "")
        return cls(
            syzygy_path=path,
            local_piece_limit=int(os.environ.get("CHESS_SYZYGY_PIECE_LIMIT", str(DEFAULT_LOCAL_PIECE_LIMIT))),
            remote_enabled=remote,
            remote_timeout_s=float(os.environ.get("CHESS_TABLEBASE_REMOTE_TIMEOUT_S", "2.5")),
            max_probes=int(os.environ.get("CHESS_TABLEBASE_MAX_PROBES", "16")),
            max_child_probes=int(os.environ.get("CHESS_TABLEBASE_MAX_CHILD_PROBES", "8")),
            cache_size=int(os.environ.get("CHESS_TABLEBASE_CACHE_SIZE", "512")),
        )


_SETTINGS: TablebaseSettings | None = None


def get_tablebase_settings() -> TablebaseSettings:
    global _SETTINGS
    if _SETTINGS is None:
        _SETTINGS = TablebaseSettings.from_env()
        GLOBAL_TB_CACHE.max_entries = max(16, _SETTINGS.cache_size)
    return _SETTINGS


def reset_tablebase_settings_for_tests() -> None:
    global _SETTINGS
    _SETTINGS = None


def _position_ref_wire(board: chess.Board, request_position: dict) -> dict[str, Any]:
    moves = list(request_position.get("moves") or [])
    return {
        "start_fen": request_position.get("start_fen") or chess.STARTING_FEN,
        "moves": moves,
        "fen": board.fen(),
        "ply": len(moves),
        "piece_count": len(board.piece_map()),
        "material_key": material_key(board),
    }


def _history_availability(position: dict) -> dict[str, Any]:
    moves = position.get("moves") or []
    start = position.get("start_fen") or chess.STARTING_FEN
    return {
        "has_move_list": bool(moves),
        "start_fen_provided": "start_fen" in position and position.get("start_fen") is not None,
        "repetition_detectable": bool(moves) or start != chess.STARTING_FEN,
        "note": "Repetition history cannot be inferred from a bare FEN alone.",
    }


def _normalize(raw: RawOutcome, *, fifty_sensitive: bool) -> NormalizedOutcome:
    oc = wdl_to_outcome_class(raw.wdl)
    if oc == "unavailable":
        if raw.category in {"syzygy-win", "syzygy-loss", "maybe-win", "maybe-loss"}:
            return NormalizedOutcome(
                outcome_class="uncertain",
                claim_license="uncertain_category",
                notes=[f"Provider category '{raw.category}' is not an unconditional exact WDL."],
            )
        return NormalizedOutcome(outcome_class="unavailable", claim_license="unavailable")
    if oc in {"cursed_win", "blessed_loss"} or fifty_sensitive:
        return NormalizedOutcome(
            outcome_class=oc,
            claim_license="exact_with_50_caveat",
            notes=[
                "Cursed/blessed results and near-50-move cases require care with the actual halfmove clock.",
                "Fresh-counter Syzygy WDL is not automatically the actual-game outcome.",
            ],
        )
    return NormalizedOutcome(
        outcome_class=oc,
        claim_license="exact_fresh_counter",
        notes=["Theoretical result under provider fresh-counter / documented conventions."],
    )


def _relation(root_wdl: int | None, child_wdl_for_root: int | None) -> MoveRelation:
    if root_wdl is None or child_wdl_for_root is None:
        return "unavailable"
    # Compare coarse win/draw/loss first, then WDL class.
    def bucket(w: int) -> int:
        if w > 0:
            return 1
        if w < 0:
            return -1
        return 0

    rb, cb = bucket(root_wdl), bucket(child_wdl_for_root)
    if cb < rb:
        return "worsens"
    if cb > rb:
        return "improves"
    # Same bucket; note cursed/blessed class changes as neither improve nor worsen bucket.
    if child_wdl_for_root == root_wdl:
        return "preserves"
    # e.g. +2 → +1 still a "win" bucket but class changed — treat as preserves with caveat upstream.
    return "preserves"


def _probe_board(board: chess.Board, settings: TablebaseSettings, budget: ProbeBudget) -> tuple[Any, list[str]]:
    """Try local then optional remote. Returns (ProviderProbeResult|None, attempt notes)."""
    notes: list[str] = []
    local = LocalSyzygyProvider(settings.syzygy_path, piece_limit=settings.local_piece_limit)
    remote = RemoteLichessProvider(enabled=settings.remote_enabled, timeout_s=settings.remote_timeout_s)

    if local.configured():
        if not budget.allow():
            return None, notes + ["budget_exhausted_before_local"]
        budget.record(1, "local_probe")
        res = local.probe(board)
        notes.append(f"local:{res.failure or 'ok'}:cache={res.cache_hit}")
        if res.ok and res.raw.wdl is not None:
            return res, notes
        if res.failure == "missing_tables":
            notes.append("local_missing_tables")
        # Fall through to remote only when enabled and local did not yield exact WDL.
    else:
        notes.append("local_not_configured")

    if remote.configured():
        if not budget.allow():
            return None, notes + ["budget_exhausted_before_remote"]
        budget.record(1, "remote_probe")
        res = remote.probe(board)
        notes.append(f"remote:{res.failure or 'ok'}:cache={res.cache_hit}")
        return res, notes

    notes.append("remote_disabled")
    return None, notes


def _status_wire(board: chess.Board) -> dict[str, Any]:
    st = game_status(board)
    return {
        "state": st.state,
        "is_game_over": st.is_game_over,
        "in_check": st.in_check,
        "winner": None if st.winner is None else ("white" if st.winner == chess.WHITE else "black"),
        "claimable_draws": list(st.claimable_draws),
        "halfmove_clock": board.halfmove_clock,
        "fullmove_number": board.fullmove_number,
    }


def _child_from_provider_move(root_raw: RawOutcome, move_payload: dict) -> MoveEvidence:
    """Build move evidence from Lichess-style move list (child category from opponent view)."""
    uci = move_payload.get("uci") or ""
    san = move_payload.get("san")
    cat = move_payload.get("category")
    from .providers.remote_lichess import _CATEGORY_WDL

    child_wdl = _CATEGORY_WDL.get(cat) if isinstance(cat, str) else None
    # Child category is for side to move after the move (= opponent). Root player view = negate.
    root_player_wdl = negate_wdl(child_wdl)
    rel = _relation(root_raw.wdl, root_player_wdl)
    return MoveEvidence(
        uci=uci,
        san=san if isinstance(san, str) else None,
        legal=True,
        child_raw=RawOutcome(
            wdl=child_wdl,
            dtz=move_payload.get("dtz") if isinstance(move_payload.get("dtz"), int) else None,
            precise_dtz=move_payload.get("precise_dtz") if isinstance(move_payload.get("precise_dtz"), int) else None,
            dtm=move_payload.get("dtm") if isinstance(move_payload.get("dtm"), int) else None,
            category=cat if isinstance(cat, str) else None,
        ),
        root_player_outcome_class=wdl_to_outcome_class(root_player_wdl),
        relation_to_root=rel,
        zeroing=move_payload.get("zeroing") if isinstance(move_payload.get("zeroing"), bool) else None,
        checkmate=bool(move_payload.get("checkmate")),
        stalemate=bool(move_payload.get("stalemate")),
        limitations=["Derived from provider move list; not a separate child network probe."]
        + (["Child category uncertain; WDL not assigned."] if child_wdl is None and cat else []),
        provenance={"source": "provider_move_list"},
    )


def _probe_children_local(
    board: chess.Board,
    root_raw: RawOutcome,
    settings: TablebaseSettings,
    budget: ProbeBudget,
    candidates: list[chess.Move] | None,
) -> tuple[list[MoveEvidence], Completeness]:
    moves = list(candidates) if candidates is not None else list(board.legal_moves)
    if candidates is None and len(moves) > settings.max_child_probes:
        moves = moves[: settings.max_child_probes]
        completeness: Completeness = "partial"
    elif candidates is None:
        completeness = "all_legal"
    else:
        completeness = "requested_subset"

    out: list[MoveEvidence] = []
    for move in moves:
        if not budget.allow():
            completeness = "partial"
            break
        san = board.san(move)
        child = board.copy(stack=False)
        child.push(move)
        if child.is_checkmate():
            # Root player delivered mate → win for root.
            out.append(
                MoveEvidence(
                    uci=move.uci(),
                    san=san,
                    child_raw=RawOutcome(wdl=-2, category="loss"),  # opponent to move is mated
                    root_player_outcome_class="win",
                    relation_to_root=_relation(root_raw.wdl, 2),
                    checkmate=True,
                    provenance={"source": "terminal_child"},
                )
            )
            continue
        if child.is_stalemate() or child.is_insufficient_material():
            out.append(
                MoveEvidence(
                    uci=move.uci(),
                    san=san,
                    child_raw=RawOutcome(wdl=0, category="draw"),
                    root_player_outcome_class="draw",
                    relation_to_root=_relation(root_raw.wdl, 0),
                    stalemate=child.is_stalemate(),
                    provenance={"source": "terminal_child"},
                )
            )
            continue
        res, _notes = _probe_board(child, settings, budget)
        if res is None or not res.ok:
            out.append(
                MoveEvidence(
                    uci=move.uci(),
                    san=san,
                    relation_to_root="unavailable",
                    limitations=["Child probe unavailable or failed."],
                    provenance={"source": "child_probe_failed", "failure": None if res is None else res.failure},
                )
            )
            continue
        root_player_wdl = negate_wdl(res.raw.wdl)
        out.append(
            MoveEvidence(
                uci=move.uci(),
                san=san,
                child_raw=res.raw,
                root_player_outcome_class=wdl_to_outcome_class(root_player_wdl),
                relation_to_root=_relation(root_raw.wdl, root_player_wdl),
                zeroing=board.is_zeroing(move),
                provenance={"source": "child_probe", "provider": res.provider, "cache_hit": res.cache_hit},
            )
        )
    return out, completeness


def probe_position_outcome(board: chess.Board, budget: ProbeBudget) -> dict[str, Any]:
    """Shared thin outcome probe for technique assessment — reuses caller's ProbeBudget.

    Does not reset budgets. Leaves actual-clock interpretation unresolved.
    Incomplete move coverage is not claimed.
    """
    settings = get_tablebase_settings()
    status = _status_wire(board)
    if status["is_game_over"]:
        return {
            "available": False,
            "wdl": None,
            "reason": "terminal",
            "game_status": status,
            "clock_interpretation": "unresolved_actual_clock",
        }
    res, notes = _probe_board(board, settings, budget)
    if res is None or not res.ok or res.raw.wdl is None:
        return {
            "available": False,
            "wdl": None,
            "dtz": None,
            "notes": notes,
            "failure": None if res is None else res.failure,
            "clock_interpretation": "unresolved_actual_clock",
        }
    fifty = abs(res.raw.wdl) == 1
    norm = _normalize(res.raw, fifty_sensitive=fifty)
    return {
        "available": True,
        "wdl": res.raw.wdl,
        "dtz": res.raw.dtz,
        "dtm": res.raw.dtm,
        "category": res.raw.category,
        "provider": res.provider,
        "cache_hit": res.cache_hit,
        "normalized": norm.to_wire() if hasattr(norm, "to_wire") else {
            "outcome_class": norm.outcome_class,
            "claim_license": norm.claim_license,
            "notes": norm.notes,
        },
        "notes": notes + [
            "WDL is from side-to-move perspective.",
            "Fresh-counter vs actual-clock interpretation is unresolved here.",
            "Cursed wins / blessed losses are not unconditional actual-game results.",
        ],
        "clock_interpretation": "unresolved_actual_clock",
        "budget": budget.to_wire(),
    }


def build_tablebase_probe_response(request: dict[str, Any]) -> dict[str, Any]:
    """POST /v1/tablebase-probe body → evidence response (no Stockfish)."""
    from .. import SCHEMA_VERSION

    t0 = time.perf_counter()
    settings = get_tablebase_settings()
    budget = ProbeBudget(max_probes=int(request.get("max_probes") or settings.max_probes))

    position = request.get("position") or {}
    try:
        board = build_board(position.get("start_fen"), position.get("moves") or [])
    except InvalidFen as exc:
        from ..errors import ContractError

        raise ContractError("invalid_fen", str(exc), 422) from exc
    except IllegalHistoryMove as exc:
        from ..errors import ContractError

        raise ContractError("illegal_move_in_history", str(exc), 422) from exc

    status = _status_wire(board)
    history = _history_availability(position)
    configured_limit = min(settings.local_piece_limit if not settings.remote_enabled else MAX_SYZYGY_PIECES, MAX_SYZYGY_PIECES)
    # Eligibility uses max we might attempt (remote can go to 7).
    elig_limit = MAX_SYZYGY_PIECES if settings.remote_enabled else settings.local_piece_limit
    eligibility = assess_eligibility(board, configured_piece_limit=elig_limit)

    include_moves = bool(request.get("include_moves", False))
    candidate_ucis = request.get("moves")
    compare_only = bool(request.get("compare_only", False))

    limitations: list[str] = [
        "Tablebase evidence is optional and distinct from Stockfish estimates.",
        "DTZ is not distance to checkmate.",
        "Raw WDL is not automatically the actual-game outcome under the current halfmove clock / history.",
    ]

    # Terminal games: do not override with TB.
    if status["is_game_over"]:
        norm = NormalizedOutcome(
            outcome_class="unavailable",
            claim_license="terminal_game",
            notes=[f"Position is already terminal ({status['state']}); tablebase probe skipped."],
        )
        return {
            "schema_version": SCHEMA_VERSION,
            "position": _position_ref_wire(board, position),
            "game_status": status,
            "history": history,
            "eligibility": eligibility.to_wire(),
            "coverage": {"status": "ineligible", "detail": "terminal_position"},
            "probe_status": "terminal_no_probe",
            "provider": "none",
            "raw_outcome": RawOutcome().to_wire(),
            "normalized_outcome": norm.to_wire(),
            "perspective": {"provider": "side_to_move", "side_to_move": "white" if board.turn == chess.WHITE else "black"},
            "metrics_available": {"wdl": False, "dtz": False, "precise_dtz": False, "dtm": False},
            "clock": {
                "halfmove_clock": board.halfmove_clock,
                "fifty_move_sensitive": False,
                "fresh_counter_semantics": True,
                "actual_clock_interpretation": "not_applicable_terminal",
            },
            "moves": [],
            "completeness": "none",
            "unique_winning_move": None,
            "provenance": {"providers_attempted": []},
            "limitations": limitations + norm.notes,
            "failure": None,
            "meta": {
                "stockfish_searches": 0,
                "llm_calls": 0,
                "probe_budget": budget.to_wire(),
                "cache": GLOBAL_TB_CACHE.stats(),
                "timing_ms": round((time.perf_counter() - t0) * 1000, 3),
                "configured_local_piece_limit": settings.local_piece_limit,
                "remote_enabled": settings.remote_enabled,
            },
        }

    if not eligibility.eligible_for_probe:
        probe_status = "ineligible" if eligibility.syzygy_castling_ineligible else "unsupported_piece_count"
        return {
            "schema_version": SCHEMA_VERSION,
            "position": _position_ref_wire(board, position),
            "game_status": status,
            "history": history,
            "eligibility": eligibility.to_wire(),
            "coverage": {"status": "ineligible", "detail": "; ".join(eligibility.reasons)},
            "probe_status": probe_status,
            "provider": "none",
            "raw_outcome": RawOutcome().to_wire(),
            "normalized_outcome": NormalizedOutcome(
                outcome_class="unavailable", claim_license="unavailable", notes=list(eligibility.reasons)
            ).to_wire(),
            "perspective": {"provider": "side_to_move", "side_to_move": "white" if board.turn == chess.WHITE else "black"},
            "metrics_available": {"wdl": False, "dtz": False, "precise_dtz": False, "dtm": False},
            "clock": {
                "halfmove_clock": board.halfmove_clock,
                "fifty_move_sensitive": False,
                "fresh_counter_semantics": True,
                "actual_clock_interpretation": "unresolved",
            },
            "moves": [],
            "completeness": "none",
            "unique_winning_move": None,
            "provenance": {"providers_attempted": []},
            "limitations": limitations + list(eligibility.reasons),
            "failure": probe_status,
            "meta": {
                "stockfish_searches": 0,
                "llm_calls": 0,
                "probe_budget": budget.to_wire(),
                "cache": GLOBAL_TB_CACHE.stats(),
                "timing_ms": round((time.perf_counter() - t0) * 1000, 3),
                "configured_local_piece_limit": settings.local_piece_limit,
                "remote_enabled": settings.remote_enabled,
            },
        }

    res, attempt_notes = _probe_board(board, settings, budget)
    if res is None:
        failure = "provider_unavailable"
        probe_status = "provider_unavailable"
        raw = RawOutcome()
        norm = NormalizedOutcome(outcome_class="unavailable", claim_license="unavailable", notes=attempt_notes)
        provider = "none"
        coverage = {"status": "not_configured", "detail": "; ".join(attempt_notes)}
        provider_moves: list[dict] = []
        latencies = []
    else:
        provider = res.provider
        raw = res.raw
        fifty_sensitive = raw.wdl in (1, -1) or (isinstance(raw.dtz, int) and abs(raw.dtz) >= 100)
        if res.failure == "uncertain_category":
            probe_status = "uncertain"
            norm = _normalize(raw, fifty_sensitive=True)
        elif res.ok and raw.wdl is not None:
            probe_status = "ok"
            norm = _normalize(raw, fifty_sensitive=fifty_sensitive)
        elif res.failure == "missing_tables":
            probe_status = "tables_missing"
            norm = NormalizedOutcome(outcome_class="unavailable", claim_license="unavailable", notes=res.limitations)
        else:
            probe_status = "provider_error"
            norm = NormalizedOutcome(outcome_class="unavailable", claim_license="unavailable", notes=res.limitations)
        coverage = {"status": res.coverage, "detail": res.failure, "cache_hit": res.cache_hit}
        failure = res.failure
        limitations = limitations + list(res.limitations)
        provider_moves = list(res.moves or [])
        latencies = [res.latency_ms]

    move_evidence: list[MoveEvidence] = []
    completeness: Completeness = "none"
    unique_winning: bool | None = None

    want_moves = include_moves or compare_only or bool(candidate_ucis)
    if want_moves and raw.wdl is not None and probe_status in {"ok", "uncertain"}:
        if provider_moves and not candidate_ucis:
            # Prefer provider-returned move list (especially remote) — no N child network calls.
            move_evidence = [_child_from_provider_move(raw, m) for m in provider_moves]
            completeness = "all_legal" if provider_moves else "none"
        else:
            cand_moves: list[chess.Move] | None = None
            if candidate_ucis:
                cand_moves = []
                for u in candidate_ucis:
                    try:
                        mv = chess.Move.from_uci(u)
                    except ValueError:
                        move_evidence.append(MoveEvidence(uci=u, legal=False, relation_to_root="illegal"))
                        continue
                    if mv not in board.legal_moves:
                        move_evidence.append(MoveEvidence(uci=u, legal=False, relation_to_root="illegal"))
                        continue
                    cand_moves.append(mv)
            children, completeness = _probe_children_local(board, raw, settings, budget, cand_moves)
            move_evidence.extend(children)

        # Uniqueness only if every legal move classified under compatible semantics.
        if completeness == "all_legal" and move_evidence and all(
            m.relation_to_root in {"preserves", "worsens", "improves"} and m.root_player_outcome_class not in {"uncertain", "unavailable"}
            for m in move_evidence
            if m.legal
        ):
            preserving = [m for m in move_evidence if m.legal and m.relation_to_root == "preserves" and m.root_player_outcome_class == "win"]
            if raw.wdl == 2:
                unique_winning = len(preserving) == 1
            else:
                unique_winning = False
        else:
            unique_winning = None  # cannot license "only winning move"

    metrics_available = {
        "wdl": raw.wdl is not None,
        "dtz": raw.dtz is not None,
        "precise_dtz": raw.precise_dtz is not None,
        "dtm": raw.dtm is not None,
    }

    return {
        "schema_version": SCHEMA_VERSION,
        "position": _position_ref_wire(board, position),
        "game_status": status,
        "history": history,
        "eligibility": eligibility.to_wire(),
        "coverage": coverage,
        "probe_status": probe_status,
        "provider": provider,
        "raw_outcome": raw.to_wire(),
        "normalized_outcome": norm.to_wire(),
        "perspective": {
            "provider": "side_to_move",
            "side_to_move": "white" if board.turn == chess.WHITE else "black",
        },
        "metrics_available": metrics_available,
        "clock": {
            "halfmove_clock": board.halfmove_clock,
            "fifty_move_sensitive": bool(raw.wdl in (1, -1) or (isinstance(raw.dtz, int) and abs(raw.dtz) >= 100)),
            "fresh_counter_semantics": provider == "local_syzygy",
            "actual_clock_interpretation": "unresolved",
            "note": "Exact clock-aware outcome is not manufactured from rounded DTZ and halfmove.",
        },
        "moves": [m.to_wire() for m in move_evidence],
        "completeness": completeness,
        "unique_winning_move": unique_winning,
        "provenance": {
            "providers_attempted": attempt_notes,
            "evidence_id": f"tb:{provider}:{board.fen()}",
        },
        "limitations": limitations + list(norm.notes),
        "failure": failure,
        "meta": {
            "stockfish_searches": 0,
            "llm_calls": 0,
            "probe_budget": budget.to_wire(),
            "cache": GLOBAL_TB_CACHE.stats(),
            "timing_ms": round((time.perf_counter() - t0) * 1000, 3),
            "provider_latency_ms": latencies,
            "configured_local_piece_limit": settings.local_piece_limit,
            "remote_enabled": settings.remote_enabled,
            "serialized_hint_bytes": None,
        },
    }
