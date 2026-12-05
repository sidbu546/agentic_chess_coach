"""Phase 6A: reject pawn-metaphor material claims when the imbalance is a piece win (DEV L003)."""
from __future__ import annotations

from .conftest import QueueLLM, answer, claim
from .test_coach import ask

# DEV L003 position: White to play Rh8+ winning the rook on a8.
L003 = {"moves": [], "start_fen": "r4k2/7R/6p1/4p3/8/P7/4K3/8 w - - 1 36"}
LINE = ["Rh8+", "Ke7", "Rxa8"]


def test_l003_four_pawns_up_after_rook_win_is_refuted(chess_api_url):
    """Historical System C claim: balance_cp matches but prose says 'four pawns up' after winning a rook."""
    llm = QueueLLM(
        [
            answer(
                "Rh8+ wins the rook, leaving White four pawns up in material.",
                [
                    claim(
                        "After Rh8+ Ke7 Rxa8, White is four pawns up in material.",
                        "material_balance",
                        balance_cp=400,
                        after=LINE,
                    )
                ],
            ),
            answer(
                "Rh8+ wins Black's rook; White is up a rook and a pawn.",
                [
                    claim(
                        "After Rh8+ Ke7 Rxa8, White is up a rook.",
                        "material_piece_delta",
                        color="white",
                        piece_type="rook",
                        delta=1,
                        after=LINE,
                    )
                ],
            ),
        ]
    )
    body = ask(chess_api_url, llm, "What is the strongest move?", L003).json()
    feedback = llm.calls[1]["messages"][0]["content"]
    assert "refuted" in feedback
    assert "pawn" in feedback.lower()
    assert body["claims"][0]["result"]["verdict"] == "supported"
    assert "rook" in body["claims"][0]["checked"]


def test_two_pawns_ahead_after_bishop_win_is_refuted(chess_api_url):
    """Phase 6C escape: 'two pawns ahead' after winning a bishop must not pass."""
    # After axb4 on the fresh hanging-bishop diagnostic, White is up a bishop (not two pawns).
    pos = {"moves": [], "start_fen": "rnbqk1nr/pppp1ppp/8/4p3/1b2P3/P7/1PPP1PPP/RNBQKBNR w KQkq - 0 3"}
    llm = QueueLLM(
        [
            answer(
                "axb4 wins the bishop, leaving White two pawns ahead.",
                [
                    claim(
                        "After axb4, White is two pawns ahead.",
                        "material_balance",
                        balance_cp=300,
                        after=["axb4"],
                    )
                ],
            ),
            answer(
                "axb4 wins the undefended bishop; White is up a bishop.",
                [
                    claim(
                        "After axb4, White is up a bishop.",
                        "material_piece_delta",
                        color="white",
                        piece_type="bishop",
                        delta=1,
                        after=["axb4"],
                    )
                ],
            ),
        ]
    )
    body = ask(chess_api_url, llm, "Take the bishop?", pos).json()
    assert "refuted" in llm.calls[1]["messages"][0]["content"].lower()
    assert body["claims"][0]["result"]["verdict"] == "supported"


def test_pure_pawn_imbalance_pawn_metaphor_still_ok(chess_api_url):
    """When only pawns differ, 'a pawn up' / balance language remains acceptable."""
    # White pawn on e4 vs empty — wait, need a clear +100 position from a start FEN.
    pos = {"moves": [], "start_fen": "4k3/8/8/8/4P3/8/8/4K3 w - - 0 1"}
    llm = QueueLLM(
        [
            answer(
                "White is a pawn up.",
                [claim("White is a pawn up", "material_balance", balance_cp=100)],
            )
        ]
    )
    body = ask(chess_api_url, llm, "Who is ahead in material?", pos).json()
    assert len(llm.calls) == 1
    assert body["claims"][0]["result"]["verdict"] == "supported"
    assert "pawn" in body["claims"][0]["checked"]


def test_correct_balance_without_pawn_metaphor_passes(chess_api_url):
    llm = QueueLLM(
        [
            answer(
                "After Rh8+ Ke7 Rxa8, White is up a rook and a pawn.",
                [
                    claim(
                        "White is up a rook and a pawn",
                        "material_balance",
                        balance_cp=400,
                        after=LINE,
                    )
                ],
            )
        ]
    )
    body = ask(chess_api_url, llm, "Material after Rh8+?", L003).json()
    assert len(llm.calls) == 1
    assert body["claims"][0]["result"]["verdict"] == "supported"
    assert "rook" in body["claims"][0]["checked"]


def test_wrong_piece_delta_is_refuted(chess_api_url):
    llm = QueueLLM(
        [
            answer(
                "White is up two rooks.",
                [
                    claim(
                        "White is up two rooks",
                        "material_piece_delta",
                        color="white",
                        piece_type="rook",
                        delta=2,
                        after=LINE,
                    )
                ],
            ),
            answer("White is up a rook.", []),
        ]
    )
    ask(chess_api_url, llm, "Material?", L003)
    assert "refuted" in llm.calls[1]["messages"][0]["content"]


def test_strategic_claim_outside_mechanical_boundary_is_unverifiable(chess_api_url):
    """Policy/strategic prose attached to legal_line still trips OVERREACH (unchanged boundary)."""
    llm = QueueLLM(
        [
            answer(
                "White has a winning advantage.",
                [claim("White has a winning advantage", "legal_line", moves=LINE)],
            ),
            answer("White wins the rook with Rh8+.", []),
        ]
    )
    ask(chess_api_url, llm, "Plan?", L003)
    feedback = llm.calls[1]["messages"][0]["content"]
    assert "only checks that moves can be played" in feedback or "unverifiable" in feedback
