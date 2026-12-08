"""Derived Variation Evidence — factual Core-backed opening evidence.

Strategic purpose is never inferred here. See ``epistemic_caution`` on outputs.
"""
from __future__ import annotations

from typing import Any

import chess

from ..rules.mobility import piece_mobility
from ..rules.relationship_diff import relationship_diff, snapshot_relationships
from ..rules.structure import structure_snapshot
from .cache import FINGERPRINT_CACHE
from .graph import OpeningGraph, get_graph, replay_sans
from .keys import POSITION_KEY_VERSION, board_from_fen, position_key


EPISTEMIC_CAUTION = (
    "Derived Variation Evidence records mechanically observable consequences only. "
    "Feature differences do not establish strategic purpose, plan quality, or engine preference. "
    "Geometric attacks are not necessarily legal actions; undeveloped-minor lists are development "
    "proxies, not development-quality judgments; legal pawn advances are not validated pawn breaks."
)


def _piece_map(board: chess.Board) -> dict[str, str]:
    return {chess.square_name(sq): piece.symbol() for sq, piece in board.piece_map().items()}


def _mobility_summary(board: chess.Board) -> dict[str, Any]:
    out: dict[str, Any] = {"white": {"total_legal_moves": 0, "pieces": 0}, "black": {"total_legal_moves": 0, "pieces": 0}}
    for color, side in ((chess.WHITE, "white"), (chess.BLACK, "black")):
        for pt in (chess.KNIGHT, chess.BISHOP, chess.ROOK, chess.QUEEN):
            for sq in board.pieces(pt, color):
                fact = piece_mobility(board, sq)
                if not fact:
                    continue
                out[side]["total_legal_moves"] += int(fact.legal_moves)
                out[side]["pieces"] += 1
    return out


def _king_info(board: chess.Board) -> dict[str, Any]:
    return {
        "white_king": chess.square_name(board.king(chess.WHITE)) if board.king(chess.WHITE) is not None else None,
        "black_king": chess.square_name(board.king(chess.BLACK)) if board.king(chess.BLACK) is not None else None,
        "castling": board.castling_xfen(),
    }


def _legal_pawn_advances(board: chess.Board, limit: int = 12) -> list[dict[str, str]]:
    """Legal pawn non-captures that change structure candidates — not thematic breaks."""
    advances = []
    for move in board.legal_moves:
        piece = board.piece_at(move.from_square)
        if not piece or piece.piece_type != chess.PAWN:
            continue
        if board.is_capture(move):
            continue
        advances.append({"san": board.san(move), "uci": move.uci()})
        if len(advances) >= limit:
            break
    return advances


def fingerprint_board(board: chess.Board, *, use_cache: bool = True) -> dict[str, Any]:
    key = position_key(board)

    def build() -> dict[str, Any]:
        snap = snapshot_relationships(board)
        return {
            "position_key": key,
            "fen": board.fen(),
            "turn": "white" if board.turn else "black",
            "structure": snap.get("structure") or structure_snapshot(board),
            "hanging": snap.get("hanging"),
            "pins": snap.get("pins"),
            "check": snap.get("check"),
            "material_summary": snap.get("material_summary"),
            "balance_cp": snap.get("balance_cp"),
            "mobility_summary": _mobility_summary(board),
            "kings": _king_info(board),
            "piece_map": _piece_map(board),
            "legal_pawn_advances_sample": _legal_pawn_advances(board),
            "epistemic_caution": EPISTEMIC_CAUTION,
            "provenance": {
                "layer": "derived_variation_evidence",
                "core": ["structure_snapshot", "snapshot_relationships", "piece_mobility"],
            },
        }

    if use_cache:
        return FINGERPRINT_CACHE.get_or_set(f"fp:{POSITION_KEY_VERSION}:{key}", build)
    return build()


def piece_map_delta(before: dict[str, str], after: dict[str, str]) -> dict[str, Any]:
    b_items, a_items = set(before.items()), set(after.items())
    return {
        "only_before": sorted(dict(b_items - a_items).items()),
        "only_after": sorted(dict(a_items - b_items).items()),
    }


def dve_for_board(board: chess.Board, *, use_cache: bool = True) -> dict[str, Any]:
    return fingerprint_board(board, use_cache=use_cache)


def dve_along_entry(entry_id: str, graph: OpeningGraph | None = None) -> dict[str, Any]:
    """DVE for a catalog entry: defining fingerprint + diff vs parent ply."""
    graph = graph or get_graph()
    entry = graph.get_entry(entry_id)
    if not entry:
        raise KeyError(entry_id)
    board, _keys = replay_sans(entry.sans)
    child_fp = fingerprint_board(board)
    parent_diff = None
    distinguishing = None
    if entry.sans:
        parent = chess.Board()
        for san in entry.sans[:-1]:
            parent.push_san(san)
        child = parent.copy(stack=False)
        child.push_san(entry.sans[-1])
        distinguishing = {"san": entry.sans[-1], "uci": child.peek().uci()}
        rel = relationship_diff(parent, child)
        parent_diff = {
            "relationship_diff": {
                "new_hanging": rel["new_hanging"],
                "resolved_hanging": rel["resolved_hanging"],
                "new_pins": rel["new_pins"],
                "resolved_pins": rel["resolved_pins"],
                "material_delta_cp": rel["material_delta_cp"],
                "opened_attacks_by_moved_piece": rel["opened_attacks_by_moved_piece"],
                "caution": rel["caution"],
            },
            "piece_map_delta": piece_map_delta(_piece_map(parent), _piece_map(child)),
            "structure_before": rel["structure_before"],
            "structure_after": rel["structure_after"],
        }
    return {
        "entry_id": entry.entry_id,
        "eco": entry.eco,
        "name": entry.name,
        "family": entry.family,
        "defining_key": entry.defining_key,
        "distinguishing_move": distinguishing,
        "fingerprint": child_fp,
        "vs_parent_ply": parent_diff,
        "epistemic_caution": EPISTEMIC_CAUTION,
        "hooks_for_phase_7b": {
            "family": entry.family,
            "variation_path": list(entry.variation_path),
            "position_key": entry.defining_key,
            "applicable_concept_ids": [],  # filled in 7B
        },
    }


def dve_from_fen(fen: str, *, use_cache: bool = True) -> dict[str, Any]:
    return fingerprint_board(board_from_fen(fen), use_cache=use_cache)


def peer_snapshot_delta(board_a: chess.Board, board_b: chess.Board) -> dict[str, Any]:
    """Absolute peer comparison — not single-move relationship_diff semantics."""
    fa = fingerprint_board(board_a)
    fb = fingerprint_board(board_b)
    return {
        "kind": "peer_position_delta",
        "position_key_a": fa["position_key"],
        "position_key_b": fb["position_key"],
        "piece_map_delta": piece_map_delta(fa["piece_map"], fb["piece_map"]),
        "mobility_summary_a": fa["mobility_summary"],
        "mobility_summary_b": fb["mobility_summary"],
        "kings_a": fa["kings"],
        "kings_b": fb["kings"],
        "structure_a": fa["structure"],
        "structure_b": fb["structure"],
        "hanging_a": fa["hanging"],
        "hanging_b": fb["hanging"],
        "pins_a": fa["pins"],
        "pins_b": fb["pins"],
        "caution": (
            "Peer deltas compare two absolute positions. Do not interpret them as the "
            "effect of a single legal move unless the positions are consecutive."
        ),
        "epistemic_caution": EPISTEMIC_CAUTION,
    }
