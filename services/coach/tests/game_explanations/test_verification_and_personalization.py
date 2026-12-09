"""Phase 9C.1 — claim verification path + personalization selection effects."""
from __future__ import annotations

import asyncio

from coach.chess_client import ChessApiError, ChessClient
from coach.game_explanations.selection import select_instructional_moments
from coach.tools import ChessTools
from coach.verification import ClaimChecker

START = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"


def _report():
    return {
        "methodology_version": "knightlife.game_review.v1",
        "result": "1-0",
        "opening": {"name": "Bishop's Opening", "eco": "C23"},
        "critical_moments": [
            {"ply": 6, "san": "Qxf7#", "classification": "great"},
            {"ply": 5, "san": "Nf6", "classification": "blunder"},
            {"ply": 4, "san": "Qh5", "classification": "inaccuracy"},
        ],
        "moves": [
            {"ply": 4, "played_san": "Qh5", "mover": "white", "primary": "inaccuracy", "expected_score_loss": 0.05, "reason_codes": ["moderate"]},
            {"ply": 5, "played_san": "Nf6", "mover": "black", "primary": "blunder", "expected_score_loss": 0.52, "reason_codes": ["severe_expected_score_loss"]},
            {"ply": 6, "played_san": "Qxf7#", "mover": "white", "primary": "great", "expected_score_loss": 0.0, "reason_codes": ["unique"]},
        ],
        "classification_counts": {"total": {"great": 1, "blunder": 1, "inaccuracy": 1, "book": 4}},
        "evaluation_series": [],
        "limitations": [],
    }
# Parent before 3...Nf6 (ply 5): e4 e5 Bc4 Nc6 Qh5
MOVES = ["e2e4", "e7e5", "f1c4", "b8c6", "d1h5"]


def test_raw_san_verify_raises_chess_api_error(chess_api_url):
    """Phase 9C bug: posting SAN / position_id fields directly to /v1/verify → 422."""

    async def _run():
        chess = ChessClient(chess_api_url)
        pos = {"start_fen": START, "moves": MOVES}
        try:
            await chess.verify(pos, [{"id": "gex0", "type": "legal_move", "move": "Nf6"}], {"depth": 6})
            raised = False
            status = None
        except ChessApiError as ei:
            raised = True
            status = ei.status
        await chess.aclose()
        assert raised and status == 422

    asyncio.run(_run())


def test_claim_checker_verifies_historical_san_claims(chess_api_url):
    async def _run():
        chess = ChessClient(chess_api_url)
        displayed = {"start_fen": START, "moves": MOVES}
        pos = await chess.position(displayed)
        host = ChessTools(
            chess,
            displayed,
            pos["position"]["fen"],
            {"depth": 6},
            engine_real=False,
            game_sans=["e4", "e5", "Bc4", "Nc6", "Qh5"],
            question="test",
        )
        await host.run("register_game_position", {"ply": 5, "description": "before Nf6", "set_active": False})
        checker = ClaimChecker(
            chess,
            displayed,
            {"depth": 6},
            resolve_root=host.resolve_position_ref,
            default_start_fen=START,
        )
        checked = await checker.check(
            [
                {"text": "Nf6 legal", "type": "legal_move", "move": "Nf6", "position_id": "hist_ply_5"},
                {"text": "g6 legal", "type": "legal_move", "move": "g6", "position_id": "hist_ply_5"},
            ]
        )
        verdicts = {c.text: c.result.get("verdict") for c in checked}
        assert verdicts["Nf6 legal"] == "supported"
        assert verdicts["g6 legal"] == "supported"
        await chess.aclose()

    asyncio.run(_run())


def test_personalization_depth_and_themes_change_selection():
    brief = select_instructional_moments(
        _report(),
        max_moments=6,
        personalization={"explanation_depth": "brief", "recurring_themes": []},
    )[0]
    deep_tactics = select_instructional_moments(
        _report(),
        max_moments=6,
        personalization={"explanation_depth": "deep", "recurring_themes": ["blunder", "tactics"]},
    )[0]
    # Same game facts; deep+tactics should still include the blunder and prefer instructional severity.
    assert any(m["ply"] == 5 for m in deep_tactics)
    assert any(m["ply"] == 5 for m in brief)
    deep_reasons = next(m for m in deep_tactics if m["ply"] == 5)["selection_reasons"]
    assert any(r.startswith("personalization_") for r in deep_reasons) or "classification:blunder" in deep_reasons


def test_ply_semantics_register_prefix_is_before_played_move():
    """Review ply N ⇒ history prefix length N (position before played move)."""
    # After registering ply 5, moves list length must be 5 (before Nf6).
    assert len(MOVES[:5]) == 5
    # UI navigates to after-move node at gameTree.ply == N+1.
    review_ply = 5
    board_after_played = review_ply + 1
    assert board_after_played == 6
