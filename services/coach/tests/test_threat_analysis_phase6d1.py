"""Phase 6D.1: analyze_threats tool wiring + material ahead regression already in test_material_phase6a."""
from __future__ import annotations

from .conftest import QueueLLM, answer
from .test_coach import ask


def test_analyze_threats_tool_available_on_mock(chess_api_url):
    """Against mock, analyze_threats returns structured placeholder evidence."""
    llm = QueueLLM(
        [answer("axb4 takes the hanging bishop.", [])],
        tool_calls=[
            (
                "analyze_threats",
                {
                    "objective": "immediate_opportunities",
                    "proposed_move": None,
                    "candidate_move": None,
                    "focus_squares": None,
                    "hypothesis": "take hanging bishop on b4",
                },
            )
        ],
    )
    pos = {"moves": [], "start_fen": "rnbqk1nr/pppp1ppp/8/4p3/1b2P3/P7/1PPP1PPP/RNBQKBNR w KQkq - 0 3"}
    body = ask(chess_api_url, llm, "Is the bishop hanging?", pos).json()
    assert "analyze_threats" in body["tools_called"]
    assert body["answer"]
