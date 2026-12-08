"""Phase 6D.2: analyze_tactics coach tool wiring against mock."""
from __future__ import annotations

from .conftest import QueueLLM, answer
from .test_coach import ask


def test_analyze_tactics_tool_on_mock(chess_api_url):
    llm = QueueLLM(
        [answer("axb4 wins the hanging bishop.", [])],
        tool_calls=[
            (
                "analyze_tactics",
                {
                    "objective": "explain_move",
                    "candidate_move": "axb4",
                    "comparison_move": None,
                    "mechanism_hypothesis": "hanging",
                    "focus_squares": None,
                },
            )
        ],
    )
    pos = {"moves": [], "start_fen": "rnbqk1nr/pppp1ppp/8/4p3/1b2P3/P7/1PPP1PPP/RNBQKBNR w KQkq - 0 3"}
    body = ask(chess_api_url, llm, "Why does axb4 win material?", pos).json()
    assert "analyze_tactics" in body["tools_called"]
    assert body["answer"]
