"""The FastAPI application.

Every POST endpoint goes through the same steps, in this order:

1. the body must be JSON                       -> 400 invalid_request
2. it must match the contract's request schema -> 422 invalid_request
3. the handler runs                            -> 200, or the ContractError it raises
                                                  (422 for a bad position or PGN, 503 for no engine)

Bodies are validated against openapi.yaml directly instead of through FastAPI models,
so that validation failures have the contract's ErrorResponse shape.
"""
from __future__ import annotations

import json
import logging
from collections.abc import Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException as StarletteHTTPException

from fastapi.responses import StreamingResponse

from .. import SCHEMA_VERSION
from ..config import EXPECTED_ENGINE_VERSION, Settings
from ..engine.interactive import InteractiveEngine
from ..engine.pool import EnginePool
from ..engine.types import EngineUnavailable
from ..errors import ContractError
from ..game_analysis.document import InvalidGameDocument
from ..game_analysis.jobs import GameAnalysisJobStore
from ..handlers.analyze import analyze
from ..handlers.analyze_game import cancel_game_analysis, get_game_analysis, submit_game_analysis
from ..handlers.analyze_live import analyze_live_events
from ..handlers.compare import compare
from ..handlers.game import game
from ..handlers.health import health
from ..handlers.move import play
from ..handlers.position import describe
from ..handlers.review_move import review_move
from ..handlers.strategic_reasoning import analyze_strategy
from ..handlers.tactical_mechanism import analyze_tactics
from ..handlers.threat_analysis import analyze_threats
from ..handlers.opening_context import opening_context
from ..handlers.endgame_context import endgame_context
from ..handlers.endgame_investigation import analyze_endgame
from ..handlers.tablebase_probe import tablebase_probe
from ..handlers.verify import verify
from .validation import Contract

log = logging.getLogger("chess_service")

Handler = Callable[[dict, EnginePool | None], dict]

POST_ROUTES: dict[str, tuple[str, Handler]] = {
    "/v1/position": ("PositionRequest", lambda body, pool: describe(body)),
    "/v1/move": ("MoveRequest", lambda body, pool: play(body)),
    "/v1/game": ("GameRequest", lambda body, pool: game(body)),
    "/v1/analyze": ("AnalyzeRequest", analyze),
    "/v1/compare": ("CompareRequest", compare),
    "/v1/review-move": ("ReviewMoveRequest", review_move),
    "/v1/analyze-threats": ("AnalyzeThreatsRequest", analyze_threats),
    "/v1/analyze-tactics": ("AnalyzeTacticsRequest", analyze_tactics),
    "/v1/analyze-strategy": ("AnalyzeStrategyRequest", analyze_strategy),
    "/v1/analyze-endgame": ("AnalyzeEndgameRequest", analyze_endgame),
    "/v1/opening-context": ("OpeningContextRequest", lambda body, pool: opening_context(body)),
    "/v1/endgame-context": ("EndgameContextRequest", lambda body, pool: endgame_context(body)),
    "/v1/tablebase-probe": ("TablebaseProbeRequest", tablebase_probe),
    "/v1/verify": ("VerifyRequest", verify),
}


def _error(status: int, code: str, message: str, details: dict | None = None) -> JSONResponse:
    return JSONResponse(ContractError(code, message, status, details).body(), status_code=status)


def _endpoint(contract: Contract, schema: str, handler: Handler):
    async def endpoint(request: Request) -> JSONResponse:
        raw = await request.body()
        try:
            body = json.loads(raw or b"{}")
        except (ValueError, RecursionError):
            return _error(400, "invalid_request", "Body is not valid JSON")
        problems = contract.errors(schema, body)
        if problems:
            return _error(422, "invalid_request", problems[0], {"problems": problems[:10]})
        pool: EnginePool | None = request.app.state.pool
        try:
            return JSONResponse(await run_in_threadpool(handler, body, pool))
        except ContractError as exc:
            return JSONResponse(exc.body(), status_code=exc.status)
        except Exception:
            log.exception("Unhandled error in %s", request.url.path)
            return _error(500, "internal", "Internal error")

    return endpoint


def _build_pool(settings: Settings) -> EnginePool | None:
    if not settings.stockfish_path:
        log.warning("STOCKFISH_PATH not set and no bundled binary found; engine endpoints degraded")
        return None
    pool = EnginePool(
        settings.stockfish_path,
        size=1,
        threads=settings.engine_threads,
        hash_mb=settings.engine_hash_mb,
        hard_timeout_s=settings.engine_hard_timeout_s,
        cache_size=settings.engine_cache_size,
    )
    try:
        engine_id = pool.start()
    except EngineUnavailable as exc:
        log.error("engine_start_failed err=%s", exc)
        pool.stop()
        return None
    if settings.require_stockfish_17_1 and engine_id.version != EXPECTED_ENGINE_VERSION:
        log.error(
            "engine_version_mismatch got=%r expected=%r; refusing to use this binary",
            engine_id.version, EXPECTED_ENGINE_VERSION,
        )
        pool.stop()
        return None
    log.info("engine_ready name=%s version=%s path=%s", engine_id.name, engine_id.version, settings.stockfish_path)
    return pool


def _build_interactive(settings: Settings) -> InteractiveEngine | None:
    """Second Stockfish process for continuous UI analysis (isolated from coach FIFO)."""
    if not settings.stockfish_path:
        return None
    interactive = InteractiveEngine(
        settings.stockfish_path,
        threads=settings.interactive_threads,
        hash_mb=settings.interactive_hash_mb,
    )
    try:
        engine_id = interactive.start()
    except EngineUnavailable as exc:
        log.error("interactive_engine_start_failed err=%s", exc)
        interactive.shutdown()
        return None
    if settings.require_stockfish_17_1 and engine_id.version != EXPECTED_ENGINE_VERSION:
        log.error(
            "interactive_engine_version_mismatch got=%r expected=%r",
            engine_id.version, EXPECTED_ENGINE_VERSION,
        )
        interactive.shutdown()
        return None
    log.info(
        "interactive_engine_ready name=%s version=%s threads=%s hash=%s",
        engine_id.name, engine_id.version, settings.interactive_threads, settings.interactive_hash_mb,
    )
    return interactive


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    contract = Contract(settings.contract_path)
    if contract.version != SCHEMA_VERSION:
        raise RuntimeError(f"Service implements contract {SCHEMA_VERSION} but {contract.path} is {contract.version}")

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.pool = _build_pool(settings)
        app.state.interactive = _build_interactive(settings)
        jobs = GameAnalysisJobStore(app.state.pool)
        jobs.start()
        app.state.game_analysis_jobs = jobs
        try:
            yield
        finally:
            jobs = getattr(app.state, "game_analysis_jobs", None)
            if jobs is not None:
                jobs.stop()
            app.state.game_analysis_jobs = None
            interactive = getattr(app.state, "interactive", None)
            if interactive is not None:
                interactive.shutdown()
            app.state.interactive = None
            pool = getattr(app.state, "pool", None)
            if pool is not None:
                pool.stop()
            app.state.pool = None

    app = FastAPI(
        title="Think64 chess truth service",
        version=SCHEMA_VERSION,
        docs_url=None,
        redoc_url=None,
        openapi_url=None,
        lifespan=lifespan,
    )
    app.state.settings = settings
    app.state.contract = contract
    app.state.pool = None
    app.state.interactive = None
    app.state.game_analysis_jobs = None

    cors: dict = {"allow_methods": ["GET", "POST", "OPTIONS"], "allow_headers": ["*"]}
    if settings.cors_origins:
        cors["allow_origins"] = list(settings.cors_origins)
    else:
        cors["allow_origin_regex"] = LOCAL_ORIGIN_REGEX
    app.add_middleware(CORSMiddleware, **cors)

    @app.get("/v1/health", response_model=None)
    async def health_endpoint(request: Request) -> JSONResponse:
        return JSONResponse(health(request.app.state.pool))

    for path, (schema, handler) in POST_ROUTES.items():
        app.add_api_route(path, _endpoint(contract, schema, handler), methods=["POST"], response_model=None)

    @app.post("/v1/analyze-live", response_model=None)
    async def analyze_live_endpoint(request: Request):
        """Server-Sent Events stream of continuous MultiPV analysis.

        Body: { position, multipv?, max_depth?, reset_game? }.
        Not part of the published OpenAPI contract (UI-only interactive session).
        """
        raw = await request.body()
        try:
            body = json.loads(raw or b"{}")
        except (ValueError, RecursionError):
            return _error(400, "invalid_request", "Body is not valid JSON")
        if not isinstance(body, dict) or "position" not in body:
            return _error(422, "invalid_request", "Missing required property: position")
        interactive: InteractiveEngine | None = getattr(request.app.state, "interactive", None)
        if interactive is None:
            return _error(503, "engine_unavailable", "Interactive Stockfish is not available")

        def event_stream():
            # Cleanup is owned by InteractiveEngine.stream(); a newer /v1/analyze-live
            # call stops the prior search via generation bump. Do not stop_search() here
            # or a reconnect would kill the replacement session.
            yield from analyze_live_events(body, interactive)

        return StreamingResponse(
            event_stream(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )

    @app.post("/v1/analyze-game", response_model=None)
    async def analyze_game_submit(request: Request):
        """Submit a full-game analysis job (Phase 9A). Not part of OpenAPI yet."""
        raw = await request.body()
        try:
            body = json.loads(raw or b"{}")
        except (ValueError, RecursionError):
            return _error(400, "invalid_request", "Body is not valid JSON")
        if not isinstance(body, dict):
            return _error(422, "invalid_request", "Body must be a JSON object")
        store: GameAnalysisJobStore | None = getattr(request.app.state, "game_analysis_jobs", None)
        try:
            return JSONResponse(await run_in_threadpool(submit_game_analysis, store, body))
        except InvalidGameDocument as exc:
            return JSONResponse(exc.body(), status_code=exc.status)
        except ContractError as exc:
            return JSONResponse(exc.body(), status_code=exc.status)

    @app.get("/v1/analyze-game/{job_id}", response_model=None)
    async def analyze_game_get(job_id: str, request: Request):
        store: GameAnalysisJobStore | None = getattr(request.app.state, "game_analysis_jobs", None)
        payload = await run_in_threadpool(get_game_analysis, store, job_id)
        if payload is None:
            return _error(404, "invalid_request", f"Unknown game analysis job {job_id}")
        return JSONResponse(payload)

    @app.post("/v1/analyze-game/{job_id}/cancel", response_model=None)
    async def analyze_game_cancel(job_id: str, request: Request):
        store: GameAnalysisJobStore | None = getattr(request.app.state, "game_analysis_jobs", None)
        payload = await run_in_threadpool(cancel_game_analysis, store, job_id)
        if payload is None:
            return _error(404, "invalid_request", f"Unknown game analysis job {job_id}")
        return JSONResponse(payload)

    @app.exception_handler(StarletteHTTPException)
    async def http_error(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        if exc.status_code == 404:
            message = f"No endpoint {request.url.path}"
        elif exc.status_code == 405:
            message = f"Method {request.method} is not allowed for {request.url.path}"
        else:
            message = str(exc.detail)
        return JSONResponse(ContractError("invalid_request", message).body(),
                            status_code=exc.status_code, headers=exc.headers)

    return app


# Re-export for CORS regex used above.
from ..config import LOCAL_ORIGIN_REGEX  # noqa: E402
