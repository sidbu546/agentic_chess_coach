"""Parse and validate the pinned Lichess chess-openings CC0 TSV catalog."""
from __future__ import annotations

import csv
import hashlib
import json
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterator

import chess

from .keys import parse_pgn_moves, position_key
from .paths import LICHESS_DIR, PIN_PATH, TSV_NAMES


@dataclass(frozen=True)
class OpeningEntry:
    """One named opening line from the upstream dataset."""

    entry_id: str
    eco: str
    name: str
    pgn: str
    sans: tuple[str, ...]
    defining_key: str
    family: str  # text before ':' in name, else full name
    source_file: str
    source_row: int

    @property
    def variation_path(self) -> tuple[str, ...]:
        # "Sicilian Defense: Najdorf Variation, English Attack" -> parts
        if ":" not in self.name:
            return (self.name,)
        family, rest = self.name.split(":", 1)
        parts = [family.strip()]
        for chunk in rest.split(","):
            c = chunk.strip()
            if c:
                parts.append(c)
        return tuple(parts)


@dataclass
class CatalogParseReport:
    entries: list[OpeningEntry] = field(default_factory=list)
    skipped: list[dict] = field(default_factory=list)
    pin: dict = field(default_factory=dict)
    file_sha256: dict[str, str] = field(default_factory=dict)


def _stable_id(eco: str, name: str, pgn: str) -> str:
    h = hashlib.sha1(f"{eco}\n{name}\n{pgn}".encode("utf-8")).hexdigest()[:16]
    return f"lo_{h}"


def _family(name: str) -> str:
    return name.split(":", 1)[0].strip() if ":" in name else name.strip()


def load_pin(path: Path = PIN_PATH) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def iter_tsv_rows(data_dir: Path = LICHESS_DIR) -> Iterator[tuple[str, int, dict[str, str]]]:
    for fname in TSV_NAMES:
        path = data_dir / fname
        with path.open(newline="", encoding="utf-8") as fh:
            reader = csv.DictReader(fh, delimiter="\t")
            for i, row in enumerate(reader, start=2):  # header is line 1
                yield fname, i, row


def parse_catalog(data_dir: Path = LICHESS_DIR) -> CatalogParseReport:
    report = CatalogParseReport(pin=load_pin(data_dir / "PIN.json") if (data_dir / "PIN.json").exists() else {})
    for fname in TSV_NAMES:
        path = data_dir / fname
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        report.file_sha256[fname] = digest

    for fname, row_no, row in iter_tsv_rows(data_dir):
        eco = (row.get("eco") or "").strip()
        name = (row.get("name") or "").strip()
        pgn = (row.get("pgn") or "").strip()
        if not eco or not name or not pgn:
            report.skipped.append({"file": fname, "row": row_no, "reason": "missing_fields", "row_data": row})
            continue
        sans = parse_pgn_moves(pgn)
        board = chess.Board()
        try:
            for san in sans:
                board.push_san(san)
        except ValueError as exc:
            report.skipped.append(
                {
                    "file": fname,
                    "row": row_no,
                    "reason": "illegal_replay",
                    "eco": eco,
                    "name": name,
                    "error": str(exc),
                }
            )
            continue
        entry = OpeningEntry(
            entry_id=_stable_id(eco, name, pgn),
            eco=eco,
            name=name,
            pgn=pgn,
            sans=tuple(sans),
            defining_key=position_key(board),
            family=_family(name),
            source_file=fname,
            source_row=row_no,
        )
        report.entries.append(entry)
    return report
