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

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from starlette.concurrency import run_in_threadpool
from starlette.exceptions import HTTPException as StarletteHTTPException

from .. import SCHEMA_VERSION
from ..config import LOCAL_ORIGIN_REGEX, Settings
from ..errors import ContractError
from ..handlers.analyze import analyze
from ..handlers.compare import compare
from ..handlers.game import game
from ..handlers.health import health
from ..handlers.move import play
from ..handlers.position import describe
from ..handlers.verify import verify
from .validation import Contract

log = logging.getLogger("chess_service")

# path -> (request schema in openapi.yaml, handler)
POST_ROUTES: dict[str, tuple[str, Callable[[dict], dict]]] = {
    "/v1/position": ("PositionRequest", describe),
    "/v1/move": ("MoveRequest", play),
    "/v1/game": ("GameRequest", game),
    "/v1/analyze": ("AnalyzeRequest", analyze),
    "/v1/compare": ("CompareRequest", compare),
    "/v1/verify": ("VerifyRequest", verify),
}


def _error(status: int, code: str, message: str, details: dict | None = None) -> JSONResponse:
    return JSONResponse(ContractError(code, message, status, details).body(), status_code=status)


def _endpoint(contract: Contract, schema: str, handler: Callable[[dict], dict]):
    async def endpoint(request: Request) -> JSONResponse:
        raw = await request.body()
        try:
            body = json.loads(raw or b"{}")
        except (ValueError, RecursionError):
            return _error(400, "invalid_request", "Body is not valid JSON")
        problems = contract.errors(schema, body)
        if problems:
            return _error(422, "invalid_request", problems[0], {"problems": problems[:10]})
        try:
            # Handlers are synchronous and CPU-bound; keep them off the event loop.
            return JSONResponse(await run_in_threadpool(handler, body))
        except ContractError as exc:
            return JSONResponse(exc.body(), status_code=exc.status)
        except Exception:
            log.exception("Unhandled error in %s", request.url.path)
            return _error(500, "internal", "Internal error")

    return endpoint


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or Settings.from_env()
    contract = Contract(settings.contract_path)
    if contract.version != SCHEMA_VERSION:
        raise RuntimeError(f"Service implements contract {SCHEMA_VERSION} but {contract.path} is {contract.version}")

    # The contract is openapi.yaml; FastAPI's generated docs would describe something else.
    app = FastAPI(title="Think64 chess truth service", version=SCHEMA_VERSION,
                  docs_url=None, redoc_url=None, openapi_url=None)
    app.state.settings = settings
    app.state.contract = contract

    cors: dict = {"allow_methods": ["GET", "POST"], "allow_headers": ["*"]}
    if settings.cors_origins:
        cors["allow_origins"] = list(settings.cors_origins)
    else:
        cors["allow_origin_regex"] = LOCAL_ORIGIN_REGEX
    app.add_middleware(CORSMiddleware, **cors)

    @app.get("/v1/health", response_model=None)
    async def health_endpoint() -> JSONResponse:
        return JSONResponse(health())

    for path, (schema, handler) in POST_ROUTES.items():
        app.add_api_route(path, _endpoint(contract, schema, handler), methods=["POST"], response_model=None)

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
