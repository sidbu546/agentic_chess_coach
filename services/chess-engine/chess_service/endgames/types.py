"""Wire-oriented tablebase evidence types (Phase 8A)."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal

ProviderName = Literal["local_syzygy", "lichess", "none"]
ProbeStatus = Literal[
    "ok",
    "terminal_no_probe",
    "ineligible",
    "unsupported_piece_count",
    "tables_missing",
    "provider_unavailable",
    "provider_error",
    "budget_exhausted",
    "uncertain",
]
CoverageStatus = Literal[
    "full",
    "partial",
    "missing_tables",
    "not_configured",
    "ineligible",
    "remote_only",
    "unknown",
]
OutcomeClass = Literal["win", "cursed_win", "draw", "blessed_loss", "loss", "uncertain", "unavailable"]
MoveRelation = Literal[
    "preserves",
    "worsens",
    "improves",
    "uncertain",
    "unavailable",
    "illegal",
    "terminal_child",
]
Completeness = Literal["all_legal", "requested_subset", "partial", "none"]


def wdl_to_outcome_class(wdl: int | None) -> OutcomeClass:
    if wdl is None:
        return "unavailable"
    return {
        2: "win",
        1: "cursed_win",
        0: "draw",
        -1: "blessed_loss",
        -2: "loss",
    }.get(wdl, "uncertain")


def negate_wdl(wdl: int | None) -> int | None:
    """Invert side-to-move WDL to the previous player's perspective."""
    if wdl is None:
        return None
    return -int(wdl)


@dataclass
class RawOutcome:
    wdl: int | None = None
    dtz: int | None = None
    precise_dtz: int | None = None
    dtm: int | None = None
    category: str | None = None
    dtz_rounded: bool | None = None

    def to_wire(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class NormalizedOutcome:
    """Coaching-facing labels; does not invent clock-aware certainty."""

    outcome_class: OutcomeClass
    perspective: Literal["side_to_move", "root_player"] = "side_to_move"
    claim_license: Literal[
        "exact_fresh_counter",
        "exact_with_50_caveat",
        "uncertain_category",
        "unavailable",
        "terminal_game",
    ] = "unavailable"
    notes: list[str] = field(default_factory=list)

    def to_wire(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class MoveEvidence:
    uci: str
    san: str | None = None
    legal: bool = True
    child_raw: RawOutcome | None = None
    root_player_outcome_class: OutcomeClass = "unavailable"
    relation_to_root: MoveRelation = "unavailable"
    zeroing: bool | None = None
    checkmate: bool = False
    stalemate: bool = False
    limitations: list[str] = field(default_factory=list)
    provenance: dict[str, Any] = field(default_factory=dict)

    def to_wire(self) -> dict[str, Any]:
        d = asdict(self)
        if self.child_raw is not None:
            d["child_raw"] = self.child_raw.to_wire()
        return d
