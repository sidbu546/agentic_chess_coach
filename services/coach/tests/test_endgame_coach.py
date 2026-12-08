"""Phase 8C coach endgame Path A and context integration."""
from __future__ import annotations

from fastapi.testclient import TestClient

from coach.app import create_app
from coach.config import Settings
from coach.endgame_factual import format_material_factual, format_terminal_factual
from tests.conftest import QueueLLM, answer


def settings(url: str) -> Settings:
    return Settings(chess_api_url=url, llm="scripted", db_path=":memory:")


def ask(url: str, llm, question: str, position: dict | None = None, **extra):
    with TestClient(create_app(settings(url), llm=llm)) as client:
        body = {"question": question, "position": position or {"moves": []}, "depth": "auto", **extra}
        return client.post("/v1/coach/ask", json=body)


def test_endgame_terminal_factual_zero_llm(chess_api_url):
    llm = QueueLLM([answer("should not be called")])
    # Fool's mate — White to move is checkmated
    res = ask(
        chess_api_url,
        llm,
        "Is this checkmate?",
        {
            "start_fen": "rnb1kbnr/pppp1ppp/8/4p3/6Pq/5P2/PPPPP2P/RNBQKBNR w KQkq - 1 3",
            "moves": [],
        },
    )
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["model"] == "deterministic-endgame"
    assert data["usage"]["llm_calls"] == 0
    assert "checkmate" in data["answer"].lower()
    assert len(llm.calls) == 0


def test_endgame_material_factual_helpers():
    pos = {
        "status": {"is_game_over": True, "state": "stalemate", "winner": None, "claimable_draws": []},
        "material": {"summary": "White has K+Q vs K", "balance_cp": 900},
    }
    assert "stalemate" in (format_terminal_factual(pos) or "").lower()
    assert "Material" in (format_material_factual(pos) or "")


def test_endgame_teach_prefetch_uses_scripted_synthesis(chess_api_url):
    """Conceptual path should prefetch endgame context and use one LLM synthesis (scripted)."""
    llm = QueueLLM([answer("Opposition is when the kings face each other with one square between them.")])
    res = ask(
        chess_api_url,
        llm,
        "What is opposition?",
        {"start_fen": "8/8/8/3k4/8/3K4/3P4/8 w - - 0 1", "moves": []},
    )
    assert res.status_code == 200, res.text
    data = res.json()
    assert data["usage"]["llm_calls"] == 1
    assert "endgame-context" in data["tools_used"]
    assert llm.calls
    msg = llm.calls[0]["messages"][-1]["content"]
    assert "Endgame evidence" in msg or "opposition" in msg.lower()
