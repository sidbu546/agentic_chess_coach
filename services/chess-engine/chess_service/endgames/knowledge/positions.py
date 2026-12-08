"""Representative legal endgame positions (Phase 8B).

Outcomes are not hardcoded from intuition. When tablebase evidence is available,
record it; otherwise mark outcome unresolved unless independently established.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal

import chess

PositionKind = Literal[
    "canonical_reference",
    "elementary_teaching",
    "intermediate_milestone",
    "negative_control",
    "similar_different_outcome",
    "color_reversed",
    "side_to_move_contrast",
    "non_endgame_control",
]


@dataclass(frozen=True)
class EndgamePosition:
    id: str
    fen: str
    kind: PositionKind
    title: str
    technique_ids: list[str] = field(default_factory=list)
    notes: str = ""
    provenance: dict[str, Any] = field(default_factory=dict)
    # outcome_claim: only when independently established or TB-backed in diagnostics
    outcome_claim: str | None = None  # win|draw|loss|unresolved from side to move
    outcome_basis: str | None = None

    def board(self) -> chess.Board:
        return chess.Board(self.fen)

    def to_wire(self) -> dict[str, Any]:
        return asdict(self)


def _p(ptype: str, **kw):
    return {"type": ptype, **kw}


POSITIONS: list[EndgamePosition] = [
    EndgamePosition(
        "pos_kqk_basic",
        "4k3/8/8/8/8/4K3/8/7Q w - - 0 1",
        "elementary_teaching",
        "KQK — king central, queen distant",
        ["kq_mate"],
        notes="White to move; elementary conversion start.",
        provenance=_p("independently_checked_example"),
        outcome_claim="unresolved",
        outcome_basis="prefer_tablebase",
    ),
    EndgamePosition(
        "pos_kqk_edge",
        "4k3/8/4K3/8/8/8/8/7Q w - - 0 1",
        "intermediate_milestone",
        "KQK — defender on edge, king supporting",
        ["kq_mate"],
        provenance=_p("independently_checked_example"),
        outcome_claim="unresolved",
        outcome_basis="prefer_tablebase",
    ),
    EndgamePosition(
        "pos_krk_open",
        "4k3/8/8/8/8/4K3/8/R7 w - - 0 1",
        "elementary_teaching",
        "KRK — defending king not confined",
        ["kr_mate"],
        provenance=_p("independently_checked_example"),
        outcome_claim="unresolved",
        outcome_basis="prefer_tablebase",
    ),
    EndgamePosition(
        "pos_krk_partial",
        "8/8/8/8/8/1K5R/8/1k6 w - - 0 1",
        "intermediate_milestone",
        "KRK — partial confinement toward a-file",
        ["kr_mate"],
        provenance=_p("independently_checked_example"),
        outcome_claim="unresolved",
        outcome_basis="prefer_tablebase",
    ),
    EndgamePosition(
        "pos_kbb_basic",
        "8/8/8/8/8/3K4/8/3kB2B w - - 0 1",
        "elementary_teaching",
        "Two bishops vs king",
        ["kbb_mate"],
        provenance=_p("independently_checked_example"),
        outcome_claim="unresolved",
        outcome_basis="prefer_tablebase",
    ),
    EndgamePosition(
        "pos_opp_direct",
        "8/8/8/3k4/8/3K4/3P4/8 w - - 0 1",
        "elementary_teaching",
        "Direct opposition with pawn",
        ["opposition", "key_squares"],
        notes="Opposition geometry present; outcome via TB/theory not assumed here.",
        provenance=_p("independently_checked_example"),
        outcome_claim="unresolved",
        outcome_basis="prefer_tablebase",
    ),
    EndgamePosition(
        "pos_opp_insufficient",
        "8/8/8/4k3/8/4K3/4P3/8 w - - 0 1",
        "similar_different_outcome",
        "Opposition-like KPK where conversion may fail",
        ["opposition", "key_squares"],
        notes="Used in real-provider smoke: Lichess WDL=0 (draw) with remote enabled.",
        provenance=_p(
            "independently_checked_example",
            remote_lichess_wdl=0,
            checked="phase8b_real_provider_smoke",
        ),
        outcome_claim="draw",
        outcome_basis="lichess_tablebase_wdl_0",
    ),
    EndgamePosition(
        "pos_key_access",
        "8/8/8/8/3k4/8/3P4/3K4 w - - 0 1",
        "elementary_teaching",
        "Key-square fight — king behind pawn",
        ["key_squares", "opposition"],
        provenance=_p("independently_checked_example"),
        outcome_claim="unresolved",
        outcome_basis="prefer_tablebase",
    ),
    EndgamePosition(
        "pos_pawn_race",
        "8/2p5/8/8/8/8/2P5/4K2k w - - 0 1",
        "elementary_teaching",
        "Simplified pawn race sketch",
        ["pawn_races", "square_rule"],
        notes="Illustrative; may involve tactical complications when pieces added.",
        provenance=_p("independently_checked_example"),
        outcome_claim="unresolved",
    ),
    EndgamePosition(
        "pos_breakthrough",
        "8/6p1/5p2/8/5P2/6P1/8/4K2k w - - 0 1",
        "elementary_teaching",
        "Pawn breakthrough motif sketch",
        ["pawn_races"],
        provenance=_p("established_conceptual"),
        outcome_claim="unresolved",
    ),
    EndgamePosition(
        "pos_lucena_canonical",
        "1K1k4/1P6/8/8/8/8/r7/2R5 w - - 0 1",
        "canonical_reference",
        "Lucena-style bridge building setup",
        ["lucena"],
        notes="Teaching Lucena geometry; verify pattern tier and TB separately.",
        provenance=_p("established_conceptual", source_note="standard Lucena teaching shape"),
        outcome_claim="unresolved",
        outcome_basis="prefer_tablebase",
    ),
    EndgamePosition(
        "pos_lucena_like_fail",
        "8/8/8/4k3/8/4P3/4K3/2R4r w - - 0 1",
        "negative_control",
        "KRPvKR without Lucena preconditions",
        ["lucena"],
        notes="Material matches but pawn not near promotion / kings not Lucena-placed.",
        provenance=_p("independently_checked_example"),
        outcome_claim="unresolved",
    ),
    EndgamePosition(
        "pos_philidor_canonical",
        "4k3/8/r7/4P3/8/8/8/R3K3 b - - 0 1",
        "canonical_reference",
        "Philidor — Black rook on 6th rank (third from Black) vs e5 pawn",
        ["philidor"],
        notes="Classic third-rank hold geometry for the defender.",
        provenance=_p("established_conceptual"),
        outcome_claim="unresolved",
        outcome_basis="prefer_tablebase",
    ),
    EndgamePosition(
        "pos_philidor_hold",
        "4k3/8/r7/4P3/8/8/8/4K2R b - - 0 1",
        "canonical_reference",
        "Black rook on 6th rank vs White e-pawn",
        ["philidor"],
        provenance=_p("independently_checked_example"),
        outcome_claim="unresolved",
        outcome_basis="prefer_tablebase",
    ),
    EndgamePosition(
        "pos_philidor_fail",
        "8/8/4k3/4P3/8/8/8/R3K2r w - - 0 1",
        "negative_control",
        "KRPvKR with pawn advanced / no third-rank hold",
        ["philidor"],
        provenance=_p("independently_checked_example"),
        outcome_claim="unresolved",
    ),
    EndgamePosition(
        "pos_wrong_bishop_hold",
        "7k/8/8/8/8/8/7P/5B1K w - - 0 1",
        "canonical_reference",
        "Wrong bishop + rook pawn — defender in h8 corner",
        ["wrong_bishop_rook_pawn"],
        notes="Bf1 is light; h8 is dark — classic wrong-bishop motif; Black king in promo corner.",
        provenance=_p("independently_checked_example"),
        outcome_claim="unresolved",
        outcome_basis="prefer_tablebase",
    ),
    EndgamePosition(
        "pos_wrong_bishop_cutoff",
        "8/8/8/8/8/k7/7P/5B1K w - - 0 1",
        "similar_different_outcome",
        "Wrong bishop geometry but defender far from corner",
        ["wrong_bishop_rook_pawn"],
        provenance=_p("independently_checked_example"),
        outcome_claim="unresolved",
        outcome_basis="prefer_tablebase",
    ),
    EndgamePosition(
        "pos_complex_outside_tb",
        "4k3/8/8/8/8/2N5/3B4/4K2R w - - 0 1",
        "elementary_teaching",
        "Multi-piece ending — may exceed small TB",
        ["multi_piece_conversion"],
        notes="Piece count 5; remote may still cover — treat outcome unresolved without probe.",
        provenance=_p("independently_checked_example"),
        outcome_claim="unresolved",
    ),
    EndgamePosition(
        "pos_non_endgame",
        chess.STARTING_FEN,
        "non_endgame_control",
        "Starting position — endgame concepts must not misapply",
        [],
        provenance=_p("mechanically_validated"),
        outcome_claim="unresolved",
    ),
    EndgamePosition(
        "pos_krk_black_stm",
        "4k3/8/8/8/8/4K3/8/R7 b - - 0 1",
        "side_to_move_contrast",
        "KRK with Black to move",
        ["kr_mate"],
        provenance=_p("independently_checked_example"),
        outcome_claim="unresolved",
        outcome_basis="prefer_tablebase",
    ),
    EndgamePosition(
        "pos_kqk_color_reversed",
        "7q/8/4k3/8/8/8/8/4K3 b - - 0 1",
        "color_reversed",
        "KQK roles reversed — Black attacking with queen",
        ["kq_mate"],
        provenance=_p("independently_checked_example"),
        outcome_claim="unresolved",
        outcome_basis="prefer_tablebase",
    ),
]

_BY_ID = {p.id: p for p in POSITIONS}


def get_position(position_id: str) -> EndgamePosition | None:
    return _BY_ID.get(position_id)


def all_positions() -> list[EndgamePosition]:
    return list(POSITIONS)


def validate_all_legal() -> list[str]:
    errors: list[str] = []
    for p in POSITIONS:
        try:
            b = chess.Board(p.fen)
            if not b.is_valid():
                errors.append(f"{p.id}: invalid board")
        except Exception as e:
            errors.append(f"{p.id}: {e}")
    return errors
