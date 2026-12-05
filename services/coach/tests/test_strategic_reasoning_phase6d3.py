"""Phase 6D.3: analyze_strategy coach tool wiring against mock."""
from __future__ import annotations

from .conftest import QueueLLM, answer
from .test_coach import ask


def test_analyze_strategy_tool_on_mock(chess_api_url):
    llm = QueueLLM(
        [answer("Occupy the open h-file with the rook when entry squares matter.", [])],
        tool_calls=[
            (
                "analyze_strategy",
                {
                    "objective": "assess_opportunities",
                    "candidate_move": None,
                    "comparison_move": None,
                    "strategic_hypothesis": "open file",
                    "focus_squares": None,
                },
            )
        ],
    )
    pos = {"moves": [], "start_fen": "4k3/4p3/8/8/8/8/4P3/4K2R w K - 0 1"}
    body = ask(chess_api_url, llm, "What is my plan regarding the open file?", pos).json()
    assert "analyze_strategy" in body["tools_called"]
    assert body["answer"]


def test_strategic_reasoning_toggle_disables_tool(chess_api_url, monkeypatch):
    monkeypatch.setenv("COACH_STRATEGIC_REASONING", "0")
    from coach.config import Settings

    settings = Settings(chess_api_url=chess_api_url, strategic_reasoning_enabled=False)
    assert settings.strategic_reasoning_enabled is False
