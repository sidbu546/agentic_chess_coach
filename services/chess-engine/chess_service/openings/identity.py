"""Opening identification and multi-channel catalog-state semantics."""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Sequence

import chess

from .graph import OpeningGraph, get_graph, replay_sans
from .keys import board_from_fen, position_key


@dataclass
class OpeningIdentityHit:
    entry_id: str
    eco: str
    name: str
    family: str
    defining_key: str
    role: str  # exact_named | path_associated | historical_match


@dataclass
class CatalogCoverage:
    """Where the position sits relative to the local catalog graph."""

    represented: bool
    kind: str
    # represented | intermediate_recorded | recorded_continuation_available |
    # outside_catalog_coverage | unknown_position
    recorded_continuation_available: bool
    reentered_catalog: bool
    notes: list[str] = field(default_factory=list)


@dataclass
class HistoricalPractice:
    """Separate channel — Phase 7A leaves this empty unless a caller injects data."""

    available: bool = False
    source: str | None = None
    population: str | None = None
    status: str = "not_retrieved"
    continuations: list[dict] = field(default_factory=list)


@dataclass
class SoundnessChannel:
    status: str = "not_investigated"
    note: str = "Catalog membership does not establish theoretical soundness."


@dataclass
class OpeningCatalogState:
    position_key: str
    fen: str
    identification_mode: str  # history | fen_only
    exact_identities: list[OpeningIdentityHit]
    compatible_identities: list[OpeningIdentityHit]  # all named at this key
    last_historical_match: OpeningIdentityHit | None
    historical_ancestry: list[OpeningIdentityHit]
    identity_status: str  # exact_named | multiple_compatible | last_historical | unknown
    coverage: CatalogCoverage
    historical_practice: HistoricalPractice
    soundness: SoundnessChannel
    played_sans: list[str] | None
    catalog_defining_histories: list[dict]
    caution: str = (
        "Catalog identity is not equivalent to established opening theory coverage. "
        "Absence from this dataset does not prove a position is outside theory. "
        "Historical popularity (when present) does not establish move quality."
    )

    def to_wire(self) -> dict[str, Any]:
        def hit(h: OpeningIdentityHit | None) -> dict | None:
            return asdict(h) if h else None

        return {
            "position_key": self.position_key,
            "fen": self.fen,
            "identification_mode": self.identification_mode,
            "exact_identities": [asdict(h) for h in self.exact_identities],
            "compatible_identities": [asdict(h) for h in self.compatible_identities],
            "last_historical_match": hit(self.last_historical_match),
            "historical_ancestry": [asdict(h) for h in self.historical_ancestry],
            "identity_status": self.identity_status,
            "coverage": asdict(self.coverage),
            "historical_practice": asdict(self.historical_practice),
            "soundness": asdict(self.soundness),
            "played_sans": self.played_sans,
            "catalog_defining_histories": self.catalog_defining_histories,
            "caution": self.caution,
        }


def _hit_from_entry(entry, role: str) -> OpeningIdentityHit:
    return OpeningIdentityHit(
        entry_id=entry.entry_id,
        eco=entry.eco,
        name=entry.name,
        family=entry.family,
        defining_key=entry.defining_key,
        role=role,
    )


def _deepest_named_along_keys(graph: OpeningGraph, keys: Sequence[str]) -> tuple[OpeningIdentityHit | None, list[OpeningIdentityHit]]:
    ancestry: list[OpeningIdentityHit] = []
    last: OpeningIdentityHit | None = None
    for key in keys:
        named = graph.named_entries_at(key)
        if not named:
            continue
        # Prefer longer defining lines when multiple names share a key
        named_sorted = sorted(named, key=lambda e: (len(e.sans), e.name))
        for e in named_sorted:
            h = _hit_from_entry(e, "historical_match")
            ancestry.append(h)
            last = h
    return last, ancestry


def identify_opening(
    *,
    fen: str | None = None,
    sans: Sequence[str] | None = None,
    graph: OpeningGraph | None = None,
) -> OpeningCatalogState:
    """Identify opening catalog state from history and/or FEN.

    If ``sans`` is provided, history-aware identification is used.
    FEN-only identification never invents a move history.
    """
    graph = graph or get_graph()
    played: list[str] | None = None
    keys: list[str]
    reentered = False
    outside_seen = False

    if sans is not None:
        board, keys = replay_sans(sans)
        played = list(sans)
        mode = "history"
        # Track exit/re-entry along path
        for i, key in enumerate(keys):
            node = graph.node(key)
            in_catalog = bool(node) and (bool(node.path_entry_ids) or key == graph.start_key)
            if i == 0:
                continue
            parent = keys[i - 1]
            parent_node = graph.node(parent)
            edge_recorded = False
            if parent_node:
                for edge in parent_node.outgoing.values():
                    if edge.to_key == key:
                        edge_recorded = True
                        break
            if not edge_recorded and parent_node is not None:
                # moved off recorded edges
                outside_seen = True
            if outside_seen and node and node.named_entry_ids:
                reentered = True
        fen_out = board.fen()
        key = keys[-1]
    else:
        if not fen:
            raise ValueError("fen or sans required")
        board = board_from_fen(fen)
        key = position_key(board)
        keys = [key]
        mode = "fen_only"
        fen_out = board.fen()

    node = graph.node(key)
    exact = [_hit_from_entry(e, "exact_named") for e in graph.named_entries_at(key)]
    compatible = list(exact)

    last_hist: OpeningIdentityHit | None = None
    ancestry: list[OpeningIdentityHit] = []
    if mode == "history":
        last_hist, ancestry = _deepest_named_along_keys(graph, keys)
    elif exact:
        last_hist = exact[-1]

    # Coverage classification
    notes: list[str] = []
    recorded_cont = bool(node and node.outgoing)
    if node is None:
        coverage_kind = "outside_catalog_coverage"
        represented = False
        notes.append("Position key absent from catalog graph.")
    elif exact:
        coverage_kind = "represented"
        represented = True
    elif node.path_entry_ids or key == graph.start_key:
        coverage_kind = "intermediate_recorded"
        represented = True
        notes.append("Unnamed intermediate on at least one recorded defining path.")
    else:
        # Node exists via incoming weirdness — treat as represented if edges exist
        coverage_kind = "represented" if node.outgoing or node.incoming else "outside_catalog_coverage"
        represented = coverage_kind != "outside_catalog_coverage"

    if mode == "history" and outside_seen and not exact and coverage_kind != "intermediate_recorded":
        # Left recorded edges; may still sit on an intermediate via transposition
        if node is None or (not node.path_entry_ids and not exact):
            coverage_kind = "outside_catalog_coverage"
            represented = False
            notes.append("Played move left recorded catalog edges.")

    if recorded_cont and coverage_kind in {"represented", "intermediate_recorded"}:
        # annotate continuation availability without changing kind
        pass
    elif recorded_cont:
        notes.append("Recorded catalog continuations exist from this key.")

    if reentered:
        notes.append("Path left recorded edges and later rejoined a named catalog position.")

    if exact:
        identity_status = "multiple_compatible" if len(exact) > 1 else "exact_named"
    elif last_hist:
        identity_status = "last_historical"
    else:
        identity_status = "unknown"

    defining_histories = []
    for h in exact:
        e = graph.get_entry(h.entry_id)
        if e:
            defining_histories.append(
                {
                    "entry_id": e.entry_id,
                    "eco": e.eco,
                    "name": e.name,
                    "sans": list(e.sans),
                    "label": "catalog_defining_history",
                }
            )

    coverage = CatalogCoverage(
        represented=represented,
        kind=coverage_kind,
        recorded_continuation_available=recorded_cont,
        reentered_catalog=reentered,
        notes=notes,
    )

    return OpeningCatalogState(
        position_key=key,
        fen=fen_out,
        identification_mode=mode,
        exact_identities=exact,
        compatible_identities=compatible,
        last_historical_match=last_hist,
        historical_ancestry=ancestry,
        identity_status=identity_status,
        coverage=coverage,
        historical_practice=HistoricalPractice(),
        soundness=SoundnessChannel(),
        played_sans=played,
        catalog_defining_histories=defining_histories,
    )
