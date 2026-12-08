"""Position identity keys for the opening catalog.

Uses python-chess EPD (piece placement, side to move, castling, and
*legally relevant* en passant via ``en_passant="legal"``).

Halfmove clock and fullmove number are intentionally excluded so identical
chess positions unify across move counters.

``en_passant="fen"`` is intentionally NOT used: it retains an EP target after
moves like 1.e4 even when no legal EP capture exists, which would split
equivalent positions in the graph. ``"legal"`` clears targets when no legal
EP capture exists (including when EP is only pseudo-legal due to king safety).

Repetition-dependent draw history is not part of the key: two games that
reach the same EPD via different prior repetitions share catalog identity.
Callers that need repetition context must pass explicit move history.
"""
from __future__ import annotations

import chess

# Bump when key semantics change so fingerprint caches cannot mix eras.
POSITION_KEY_VERSION = "ep_legal_v1"


def position_key(board: chess.Board) -> str:
    """Stable catalog key for a board position (no move counters)."""
    return board.epd(en_passant="legal")


def board_from_fen(fen: str) -> chess.Board:
    """Parse FEN/EPD; raises ValueError on illegal positions."""
    return chess.Board(fen)


def parse_pgn_moves(pgn: str) -> list[str]:
    """Extract SAN tokens from a catalog PGN move list (e.g. '1. e4 e5 2. Nf3')."""
    tokens: list[str] = []
    for raw in pgn.replace("\n", " ").split():
        t = raw.strip()
        if not t:
            continue
        # Drop move numbers like '1.' or '12...'
        if t[0].isdigit() and (t.endswith(".") or t.endswith("...")):
            continue
        if t[0].isdigit() and "." in t:
            # '1.e4' rare; split
            after = t.split(".", 1)[-1]
            if after:
                tokens.append(after)
            continue
        tokens.append(t)
    return tokens
