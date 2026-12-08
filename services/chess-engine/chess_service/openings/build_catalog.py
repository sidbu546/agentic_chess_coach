"""Validate catalog ingest and print measured metrics (no Stockfish / LLM)."""
from __future__ import annotations

import json
import time
from pathlib import Path

from .catalog import parse_catalog
from .graph import build_graph
from .paths import BUILT_DIR


def main() -> None:
    t0 = time.perf_counter()
    report = parse_catalog()
    t_parse = time.perf_counter() - t0
    t1 = time.perf_counter()
    graph = build_graph(report)
    t_graph = time.perf_counter() - t1

    BUILT_DIR.mkdir(parents=True, exist_ok=True)
    out = {
        "parse_seconds": round(t_parse, 4),
        "graph_build_seconds": round(t_graph, 4),
        "skipped": report.skipped[:20],
        "skipped_count": len(report.skipped),
        "metrics": graph.metrics,
    }
    path = BUILT_DIR / "catalog_metrics.json"
    path.write_text(json.dumps(out, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(out, indent=2))
    print(f"wrote {path}")


if __name__ == "__main__":
    main()
