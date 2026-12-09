"""HTTP API of the coach service.

    POST   /v1/coach/ask                 CoachRequest -> CoachResponse (see coach/schemas.py)
    POST   /v1/game-explanations         start AI Game Explanations from Game Review evidence
    GET    /v1/game-explanations/{id}    poll explanation artifact / status
    POST   /v1/game-explanations/{id}/cancel
    GET    /v1/players/{id}              player profile: level, rating, explanation depth, recurring mistakes, stats
    PATCH  /v1/players/{id}              change rating / level / explanation_depth (PlayerUpdate)
    DELETE /v1/players/{id}              forget everything stored about the player
    GET    /v1/players/{id}/sessions     past sessions, newest first
    GET    /v1/health                    which LLM and models are in use, and whether the chess API answers

    Run:  uvicorn coach.app:app --port 8065      (from services/coach)
"""
from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from typing import Any

from fastapi import FastAPI, Path
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .agent import CoachAgent
from .chess_client import ChessApiError, ChessClient
from .config import Settings
from .game_explanations import ExplanationStore, GameExplanationOrchestrator
from .llm.base import LLMAdapter, LLMError
from .llm.scripted import ScriptedAdapter
from .memory import PlayerMemory
from .schemas import PLAYER_ID, CoachRequest, GameExplanationRequest, GameUrlImportRequest, PlayerUpdate

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("coach")


def make_llm(settings: Settings) -> LLMAdapter:
    kind = settings.resolved_llm()
    if kind == "openai":
        from .llm.openai_adapter import OpenAIAdapter

        return OpenAIAdapter()
    if kind == "scripted":
        return ScriptedAdapter()
    raise ValueError(f"Unknown COACH_LLM {kind!r}")


def create_app(
    settings: Settings | None = None,
    chess: ChessClient | None = None,
    llm: LLMAdapter | None = None,
    memory: PlayerMemory | None = None,
) -> FastAPI:
    settings = settings or Settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        client = chess or ChessClient(settings.chess_api_url)
        adapter = llm or make_llm(settings)
        store = memory or PlayerMemory(settings.db_path)
        app.state.chess = client
        app.state.memory = store
        app.state.explanation_store = ExplanationStore()
        app.state.agent = CoachAgent(
            settings, client, adapter, store, explanation_store=app.state.explanation_store
        )
        app.state.explanations = GameExplanationOrchestrator(
            settings, client, adapter, store, app.state.explanation_store
        )
        app.state.llm_name = adapter.name
        log.info("coach ready: llm=%s fast=%s deep=%s chess=%s", adapter.name, settings.fast, settings.deep, settings.chess_api_url)
        yield
        if chess is None:
            await client.aclose()
        if memory is None:
            store.close()

    app = FastAPI(title="Think64 coach", version="0.1.0", lifespan=lifespan)
    app.add_middleware(CORSMiddleware, allow_origins=list(settings.cors_origins), allow_methods=["GET", "POST", "PATCH", "DELETE"], allow_headers=["Content-Type"])

    def error(status: int, code: str, message: str) -> JSONResponse:
        return JSONResponse(status_code=status, content={"error": {"code": code, "message": message}})

    @app.post("/v1/coach/ask")
    async def ask(req: CoachRequest) -> Any:
        try:
            response = await app.state.agent.ask(req)
        except ChessApiError as exc:
            if exc.code == "network":
                return error(503, "chess_api_unavailable", "The chess service isn't reachable.")
            if exc.status == 422:
                return error(422, exc.code, str(exc))
            return error(502, "chess_api_error", str(exc))
        except LLMError as exc:
            return error(503, "llm_unavailable", str(exc))
        return response.to_json()

    PlayerId = Path(pattern=PLAYER_ID)

    @app.get("/v1/players/{player_id}")
    async def get_player(player_id: str = PlayerId) -> Any:
        return app.state.memory.profile(player_id)

    @app.patch("/v1/players/{player_id}")
    async def update_player(update: PlayerUpdate, player_id: str = PlayerId) -> Any:
        return app.state.memory.update(player_id, update.model_dump(exclude_unset=True))

    @app.delete("/v1/players/{player_id}", status_code=204)
    async def forget_player(player_id: str = PlayerId) -> None:
        app.state.memory.forget(player_id)

    @app.get("/v1/players/{player_id}/sessions")
    async def player_sessions(player_id: str = PlayerId, limit: int = 10) -> Any:
        return {"sessions": app.state.memory.sessions(player_id, max(1, min(limit, 50)))}

    @app.post("/v1/game-explanations")
    async def start_game_explanation(req: GameExplanationRequest) -> Any:
        try:
            return await app.state.explanations.start(req.model_dump())
        except ChessApiError as exc:
            if exc.code == "network":
                return error(503, "chess_api_unavailable", "The chess service isn't reachable.")
            if exc.status == 422:
                return error(422, exc.code, str(exc))
            return error(502, "chess_api_error", str(exc))
        except LLMError as exc:
            return error(503, "llm_unavailable", str(exc))

    @app.get("/v1/game-explanations/{explanation_id}")
    async def get_game_explanation(explanation_id: str) -> Any:
        job = app.state.explanation_store.get(explanation_id)
        if not job:
            return error(404, "not_found", "Unknown explanation id")
        art = job["artifact"]
        return {
            "explanation_id": explanation_id,
            "status": art.get("status"),
            "updated_at": job.get("updated_at"),
            "artifact": art,
        }

    @app.post("/v1/game-explanations/{explanation_id}/cancel")
    async def cancel_game_explanation(explanation_id: str) -> Any:
        job = app.state.explanation_store.request_cancel(explanation_id)
        if not job:
            return error(404, "not_found", "Unknown explanation id")
        return {
            "explanation_id": explanation_id,
            "status": (job.get("artifact") or {}).get("status"),
            "cancel_requested": True,
        }

    @app.post("/v1/import-game-url")
    async def import_game_url(req: GameUrlImportRequest) -> Any:
        """Fetch a public PGN from Lichess or Chess.com (allowlisted HTTPS only)."""
        from .game_import import GameImportError, import_game_url as fetch_game

        try:
            return await fetch_game(req.url)
        except GameImportError as exc:
            status = {
                "invalid_url": 422,
                "unsupported_provider": 422,
                "unsupported": 422,
                "not_found": 404,
                "rate_limited": 429,
                "too_large": 413,
                "invalid_pgn": 422,
                "provider_error": 502,
                "network": 502,
            }.get(exc.code, 400)
            return error(status, exc.code, exc.message)

    @app.get("/v1/health")
    async def health() -> Any:
        try:
            chess_health = await app.state.chess.health()
        except Exception:  # health must answer even when the chess API is down
            chess_health = None
        return {
            "status": "ok" if chess_health else "degraded",
            "llm": app.state.llm_name,
            "models": {"fast": settings.fast.model, "deep": settings.deep.model},
            "chess_api": {"url": settings.chess_api_url, "engine": (chess_health or {}).get("engine")},
        }

    return app


app = create_app()
