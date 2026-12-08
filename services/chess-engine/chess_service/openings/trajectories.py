"""Representative opening trajectories from the Phase 7A position graph."""
from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Sequence

import chess

from .dve import peer_snapshot_delta
from .graph import OpeningGraph, get_graph
from .identity import OpeningCatalogState, identify_opening
from .knowledge.structures import recognize_structures
from .keys import position_key


@dataclass
class OpeningTrajectory:
    kind: str  # catalog_defining | catalog_descendant | curated_illustrative
    label: str
    start_fen: str
    start_key: str
    end_fen: str
    end_key: str
    sans_from_start: list[str]
    provenance: str
    notes: list[str] = field(default_factory=list)
    start_structures: list[str] = field(default_factory=list)
    end_structures: list[str] = field(default_factory=list)
    structural_changes: list[str] = field(default_factory=list)
    validated: bool = False

    def to_wire(self) -> dict[str, Any]:
        return {
            "kind": self.kind,
            "label": self.label,
            "start_fen": self.start_fen,
            "start_key": self.start_key,
            "end_fen": self.end_fen,
            "end_key": self.end_key,
            "sans_from_start": self.sans_from_start,
            "provenance": self.provenance,
            "notes": self.notes,
            "start_structures": self.start_structures,
            "end_structures": self.end_structures,
            "structural_changes": self.structural_changes,
            "validated": self.validated,
            "claims": [
                "Catalog descendants are illustrative, not frequency-typical or objectively best.",
            ],
        }


def _validate_replay(start_fen: str, sans: Sequence[str]) -> tuple[bool, chess.Board]:
    board = chess.Board(start_fen)
    try:
        for san in sans:
            board.push_san(san)
        return True, board
    except ValueError:
        return False, board


def _structure_delta(start: chess.Board, end: chess.Board) -> tuple[list[str], list[str], list[str]]:
    s0 = {m.structure_id for m in recognize_structures(start)}
    s1 = {m.structure_id for m in recognize_structures(end)}
    gained = sorted(s1 - s0)
    lost = sorted(s0 - s1)
    changes = [f"+{x}" for x in gained] + [f"-{x}" for x in lost]
    return sorted(s0), sorted(s1), changes


def catalog_descendant_trajectories(
    state: OpeningCatalogState,
    *,
    graph: OpeningGraph | None = None,
    max_paths: int = 3,
    max_depth: int = 12,
) -> list[OpeningTrajectory]:
    """Bounded DFS of recorded graph edges from the current key."""
    graph = graph or get_graph()
    start_key = state.position_key
    start_fen = state.fen
    out: list[OpeningTrajectory] = []
    seen_ends: set[str] = set()

    def finish_path(key: str, path_sans: list[str]) -> None:
        if not path_sans or key in seen_ends or len(out) >= max_paths:
            return
        ok, end_board = _validate_replay(start_fen, path_sans)
        start_board = chess.Board(start_fen)
        s0, s1, delta = _structure_delta(start_board, end_board) if ok else ([], [], [])
        named = graph.named_entries_at(key)
        label = named[0].name if named else f"catalog descendant +{len(path_sans)}"
        out.append(
            OpeningTrajectory(
                kind="catalog_descendant",
                label=label,
                start_fen=start_fen,
                start_key=start_key,
                end_fen=end_board.fen() if ok else "",
                end_key=key,
                sans_from_start=list(path_sans),
                provenance="opening_position_graph",
                notes=["Recorded catalog edge path; not a frequency claim."],
                start_structures=s0,
                end_structures=s1,
                structural_changes=delta,
                validated=ok,
            )
        )
        seen_ends.add(key)

    def dfs(key: str, path_sans: list[str], visited: set[str]) -> None:
        if len(out) >= max_paths:
            return
        if len(path_sans) >= max_depth:
            finish_path(key, path_sans)
            return
        edges = graph.catalog_children(key)
        if not edges:
            finish_path(key, path_sans)
            return
        # Prefer edges that lead to named positions for contrast
        ranked = sorted(
            edges,
            key=lambda e: (0 if graph.named_entries_at(e.to_key) else 1, e.san),
        )
        progressed = False
        for edge in ranked[:4]:
            if edge.to_key in visited:
                continue
            progressed = True
            dfs(edge.to_key, path_sans + [edge.san], visited | {edge.to_key})
            if len(out) >= max_paths:
                return
        if not progressed and path_sans:
            finish_path(key, path_sans)

    dfs(start_key, [], {start_key})

    # Defining paths of exact identities
    for hit in state.exact_identities[:2]:
        entry = graph.get_entry(hit.entry_id)
        if not entry or not entry.sans:
            continue
        ok, end_board = True, chess.Board()
        try:
            for san in entry.sans:
                end_board.push_san(san)
        except ValueError:
            ok = False
            continue
        s0, s1, delta = _structure_delta(chess.Board(), end_board)
        out.append(
            OpeningTrajectory(
                kind="catalog_defining",
                label=f"Defining: {hit.name}",
                start_fen=chess.STARTING_FEN,
                start_key=position_key(chess.Board()),
                end_fen=end_board.fen(),
                end_key=hit.defining_key,
                sans_from_start=list(entry.sans),
                provenance="opening_catalog_defining_path",
                notes=["Catalog defining path for this named entry."],
                start_structures=s0,
                end_structures=s1,
                structural_changes=delta,
                validated=ok,
            )
        )
    return out[: max_paths + 2]


# Curated illustrative lines with explicit provenance (sparse; not Explorer).
CURATED_ILLUSTRATIVE: list[dict[str, Any]] = [
    {
        "id": "italian_quiet_giuoco",
        "label": "Quiet Italian → Giuoco Pianissimo setup",
        "start_sans": ["e4", "e5", "Nf3", "Nc6", "Bc4", "Bc5", "c3", "Nf6", "d3"],
        "families": ["fam_italian"],
        "provenance": "curated_illustrative_textbook_line",
        "notes": ["Illustrates slow d3 Italian; not claimed best or most common."],
    },
    {
        "id": "italian_sharp_central",
        "label": "Sharper Italian central clash shape",
        "start_sans": ["e4", "e5", "Nf3", "Nc6", "Bc4", "Nf6", "d4"],
        "families": ["fam_italian"],
        "provenance": "curated_illustrative_textbook_line",
        "notes": ["Two Knights / central strike motif; soundness not asserted."],
    },
    {
        "id": "najdorf_shape",
        "label": "Najdorf ...a6 shape",
        "start_sans": ["e4", "c5", "Nf3", "d6", "d4", "cxd4", "Nxd4", "Nf6", "Nc3", "a6"],
        "families": ["fam_sicilian"],
        "provenance": "curated_illustrative_textbook_line",
        "notes": ["Canonical Najdorf move-order landmark."],
    },
    {
        "id": "classical_sicilian_shape",
        "label": "Classical Sicilian ...Nc6",
        "start_sans": ["e4", "c5", "Nf3", "d6", "d4", "cxd4", "Nxd4", "Nf6", "Nc3", "Nc6"],
        "families": ["fam_sicilian"],
        "provenance": "curated_illustrative_textbook_line",
        "notes": ["Contrasts with Najdorf ...a6."],
    },
    {
        "id": "qgd_exchange_carlsbad",
        "label": "QGD Exchange toward Carlsbad",
        "start_sans": ["d4", "d5", "c4", "e6", "Nc3", "Nf6", "cxd5", "exd5"],
        "families": ["fam_qgd"],
        "provenance": "curated_illustrative_textbook_line",
        "notes": ["Exchange structure; minority attack is conditional later."],
    },
    {
        "id": "french_advance",
        "label": "French Advance chain",
        "start_sans": ["e4", "e6", "d4", "d5", "e5"],
        "families": ["fam_french"],
        "provenance": "curated_illustrative_textbook_line",
        "notes": [],
    },
    {
        "id": "french_exchange",
        "label": "French Exchange",
        "start_sans": ["e4", "e6", "d4", "d5", "exd5", "exd5"],
        "families": ["fam_french"],
        "provenance": "curated_illustrative_textbook_line",
        "notes": [],
    },
    {
        "id": "kid_locked",
        "label": "KID Classical locked center shape",
        "start_sans": [
            "d4",
            "Nf6",
            "c4",
            "g6",
            "Nc3",
            "Bg7",
            "e4",
            "d6",
            "Nf3",
            "O-O",
            "Be2",
            "e5",
            "O-O",
            "Nc6",
            "d5",
        ],
        "families": ["fam_kid"],
        "provenance": "curated_illustrative_textbook_line",
        "notes": ["d5 lock; flank plans are conditional."],
    },
]


def curated_trajectories_for_families(family_ids: Sequence[str], *, limit: int = 3) -> list[OpeningTrajectory]:
    fam = set(family_ids)
    out: list[OpeningTrajectory] = []
    for item in CURATED_ILLUSTRATIVE:
        if fam and not (set(item["families"]) & fam):
            continue
        sans = item["start_sans"]
        end_board = chess.Board()
        try:
            for san in sans:
                end_board.push_san(san)
        except ValueError:
            continue
        start = chess.Board()
        s0, s1, delta = _structure_delta(start, end_board)
        out.append(
            OpeningTrajectory(
                kind="curated_illustrative",
                label=item["label"],
                start_fen=chess.STARTING_FEN,
                start_key=position_key(start),
                end_fen=end_board.fen(),
                end_key=position_key(end_board),
                sans_from_start=list(sans),
                provenance=item["provenance"],
                notes=list(item.get("notes") or []),
                start_structures=s0,
                end_structures=s1,
                structural_changes=delta,
                validated=True,
            )
        )
        if len(out) >= limit:
            break
    return out


def retrieve_trajectories(
    *,
    fen: str | None = None,
    sans: Sequence[str] | None = None,
    state: OpeningCatalogState | None = None,
    family_ids: Sequence[str] | None = None,
    graph: OpeningGraph | None = None,
    max_catalog: int = 2,
    max_curated: int = 2,
) -> dict[str, Any]:
    graph = graph or get_graph()
    state = state or identify_opening(fen=fen, sans=sans, graph=graph)
    catalog = catalog_descendant_trajectories(state, graph=graph, max_paths=max_catalog)
    curated = curated_trajectories_for_families(family_ids or [], limit=max_curated)
    return {
        "trajectories": [t.to_wire() for t in catalog + curated],
        "counts": {"catalog": len(catalog), "curated": len(curated)},
        "notes": [
            "No Explorer dependency; no engine precomputation.",
            "Do not treat catalog paths as frequency-typical.",
        ],
    }


def trajectory_with_dve(traj_wire: dict[str, Any]) -> dict[str, Any]:
    """Attach lightweight peer DVE between start and end (no strategic inference)."""
    wire = dict(traj_wire)
    if not wire.get("validated") or not wire.get("sans_from_start"):
        return wire
    try:
        start = chess.Board(wire["start_fen"])
        end = chess.Board(wire["end_fen"])
        delta = peer_snapshot_delta(start, end)
        wire["dve_summary"] = {
            "piece_map_delta": delta["piece_map_delta"],
            "caution": delta["caution"],
            "claims": ["Mechanical peer DVE only; strategic purpose of each move not inferred."],
        }
    except Exception as exc:  # noqa: BLE001
        wire["dve_summary"] = {"error": str(exc)}
    return wire
