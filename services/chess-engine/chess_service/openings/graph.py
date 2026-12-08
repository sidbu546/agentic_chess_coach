"""Indexed opening position graph built from catalog defining sequences.

The graph is a directed multigraph over position keys with UCI edges.
Transpositions mean a key may have multiple parents and multiple entry associations.
Cycles are possible in principle if upstream data ever contained them; traversal
helpers must track visited keys.
"""
from __future__ import annotations

from collections import defaultdict
from dataclasses import dataclass, field
from typing import Iterable

import chess

from .catalog import CatalogParseReport, OpeningEntry, parse_catalog
from .keys import position_key


@dataclass
class GraphEdge:
    uci: str
    san: str
    to_key: str


@dataclass
class PositionNode:
    key: str
    # entry_ids for which this key is the defining (final) position
    named_entry_ids: set[str] = field(default_factory=set)
    # entry_ids whose defining path visits this key (including defining)
    path_entry_ids: set[str] = field(default_factory=set)
    # ply depth samples seen when visiting along defining paths (min used for sorting)
    depths: set[int] = field(default_factory=set)
    outgoing: dict[str, GraphEdge] = field(default_factory=dict)  # uci -> edge
    incoming: set[str] = field(default_factory=set)  # from_keys


@dataclass
class OpeningGraph:
    entries: dict[str, OpeningEntry]
    nodes: dict[str, PositionNode]
    # defining_key -> entry_ids
    by_defining_key: dict[str, list[str]]
    start_key: str
    metrics: dict

    def get_entry(self, entry_id: str) -> OpeningEntry | None:
        return self.entries.get(entry_id)

    def node(self, key: str) -> PositionNode | None:
        return self.nodes.get(key)

    def named_entries_at(self, key: str) -> list[OpeningEntry]:
        node = self.nodes.get(key)
        if not node:
            return []
        return [self.entries[i] for i in sorted(node.named_entry_ids) if i in self.entries]

    def path_entries_at(self, key: str) -> list[OpeningEntry]:
        node = self.nodes.get(key)
        if not node:
            return []
        return [self.entries[i] for i in sorted(node.path_entry_ids) if i in self.entries]

    def catalog_children(self, key: str) -> list[GraphEdge]:
        node = self.nodes.get(key)
        if not node:
            return []
        return list(node.outgoing.values())

    def recorded_continuation_sans(self, key: str, limit: int = 16) -> list[dict]:
        """Short recorded catalog continuations (one ply), labeled as catalog edges."""
        out = []
        for edge in self.catalog_children(key)[:limit]:
            dest = self.nodes.get(edge.to_key)
            named = sorted(dest.named_entry_ids) if dest else []
            out.append(
                {
                    "san": edge.san,
                    "uci": edge.uci,
                    "to_key": edge.to_key,
                    "destination_named_entry_ids": named,
                    "label": "recorded_catalog_continuation",
                }
            )
        return out


def _ensure_node(nodes: dict[str, PositionNode], key: str) -> PositionNode:
    if key not in nodes:
        nodes[key] = PositionNode(key=key)
    return nodes[key]


def build_graph(report: CatalogParseReport | None = None) -> OpeningGraph:
    report = report or parse_catalog()
    entries = {e.entry_id: e for e in report.entries}
    nodes: dict[str, PositionNode] = {}
    by_defining: dict[str, list[str]] = defaultdict(list)

    start = chess.Board()
    start_key = position_key(start)
    _ensure_node(nodes, start_key).depths.add(0)

    illegal = 0
    for entry in report.entries:
        board = chess.Board()
        prev_key = position_key(board)
        _ensure_node(nodes, prev_key).path_entry_ids.add(entry.entry_id)
        ok = True
        for ply, san in enumerate(entry.sans, start=1):
            try:
                move = board.parse_san(san)
            except ValueError:
                illegal += 1
                ok = False
                break
            uci = move.uci()
            board.push(move)
            cur_key = position_key(board)
            parent = _ensure_node(nodes, prev_key)
            child = _ensure_node(nodes, cur_key)
            parent.outgoing[uci] = GraphEdge(uci=uci, san=san, to_key=cur_key)
            child.incoming.add(prev_key)
            child.path_entry_ids.add(entry.entry_id)
            child.depths.add(ply)
            parent.path_entry_ids.add(entry.entry_id)
            prev_key = cur_key
        if not ok:
            continue
        defining = _ensure_node(nodes, entry.defining_key)
        defining.named_entry_ids.add(entry.entry_id)
        by_defining[entry.defining_key].append(entry.entry_id)

    metrics = {
        "catalog_entries": len(entries),
        "skipped_upstream": len(report.skipped),
        "unique_position_keys": len(nodes),
        "named_position_keys": sum(1 for n in nodes.values() if n.named_entry_ids),
        "intermediate_or_start_keys": sum(1 for n in nodes.values() if not n.named_entry_ids),
        "edge_count": sum(len(n.outgoing) for n in nodes.values()),
        "multi_name_keys": sum(1 for n in nodes.values() if len(n.named_entry_ids) > 1),
        "illegal_during_build": illegal,
        "pin": report.pin,
        "file_sha256": report.file_sha256,
    }
    return OpeningGraph(
        entries=entries,
        nodes=nodes,
        by_defining_key=dict(by_defining),
        start_key=start_key,
        metrics=metrics,
    )


_GRAPH: OpeningGraph | None = None


def get_graph(force_reload: bool = False) -> OpeningGraph:
    global _GRAPH
    if _GRAPH is None or force_reload:
        from .cache import invalidate_fingerprint_cache

        _GRAPH = build_graph()
        invalidate_fingerprint_cache()
    return _GRAPH


def replay_sans(sans: Iterable[str]) -> tuple[chess.Board, list[str]]:
    """Replay SAN list; returns board and keys after each ply (including start)."""
    board = chess.Board()
    keys = [position_key(board)]
    for san in sans:
        board.push_san(san)
        keys.append(position_key(board))
    return board, keys
