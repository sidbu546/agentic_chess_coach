"""Async client for the chess truth API (packages/analysis-schema/openapi.yaml).

The coach never decides chess truth itself: legality, SAN, engine lines, facts and claim
verification all come from here. Switching from the mock to Person 1's service is CHESS_API_URL.
"""
from __future__ import annotations

from typing import Any

import httpx


class ChessApiError(Exception):
    def __init__(self, code: str, message: str, status: int = 0):
        super().__init__(message)
        self.code = code
        self.status = status


class ChessClient:
    def __init__(self, base_url: str, timeout: float = 60.0, transport: httpx.AsyncBaseTransport | None = None):
        self._http = httpx.AsyncClient(base_url=base_url, timeout=timeout, transport=transport)

    async def aclose(self) -> None:
        await self._http.aclose()

    async def _post(self, path: str, body: dict[str, Any]) -> dict[str, Any]:
        try:
            res = await self._http.post(path, json=body)
        except httpx.HTTPError as exc:
            raise ChessApiError("network", f"Chess API unreachable: {exc}") from exc
        data = res.json() if res.content else {}
        if res.status_code >= 400:
            err = data.get("error", {}) if isinstance(data, dict) else {}
            raise ChessApiError(err.get("code", "http"), err.get("message", f"HTTP {res.status_code}"), res.status_code)
        return data

    async def health(self) -> dict[str, Any]:
        res = await self._http.get("/v1/health")
        return res.json()

    async def position(self, position: dict[str, Any], pieces: bool = False) -> dict[str, Any]:
        return await self._post(
            "/v1/position",
            {"position": position, "include": {"legal_moves": True, "facts": True, "pieces": pieces}},
        )

    async def move(self, position: dict[str, Any], move: str, notation: str = "uci") -> dict[str, Any]:
        return await self._post("/v1/move", {"position": position, "move": move, "notation": notation})

    async def analyze(self, position: dict[str, Any], limits: dict[str, Any]) -> dict[str, Any]:
        return await self._post("/v1/analyze", {"position": position, "limits": limits})

    async def compare(self, position: dict[str, Any], moves: list[str], limits: dict[str, Any]) -> dict[str, Any]:
        return await self._post("/v1/compare", {"position": position, "moves": moves, "limits": limits})

    async def verify(self, position: dict[str, Any], claims: list[dict[str, Any]], limits: dict[str, Any]) -> dict[str, Any]:
        return await self._post("/v1/verify", {"position": position, "claims": claims, "limits": limits})

    async def review_move(self, position: dict[str, Any], move: str) -> dict[str, Any]:
        """POST /v1/review-move. `move` must be UCI; search policy is server-owned."""
        return await self._post("/v1/review-move", {"position": position, "move": move})

    async def analyze_threats(
        self,
        position: dict[str, Any],
        *,
        objective: str = "immediate_opportunities",
        proposed_move: str | None = None,
        candidate_move: str | None = None,
        focus_squares: list[str] | None = None,
    ) -> dict[str, Any]:
        """POST /v1/analyze-threats. Search policy is server-owned."""
        return await self._post(
            "/v1/analyze-threats",
            {
                "position": position,
                "objective": objective,
                "proposed_move": proposed_move,
                "candidate_move": candidate_move,
                "focus_squares": focus_squares,
            },
        )

    async def analyze_tactics(
        self,
        position: dict[str, Any],
        *,
        objective: str = "identify_mechanisms",
        candidate_move: str | None = None,
        comparison_move: str | None = None,
        mechanism_hypothesis: str | None = None,
        focus_squares: list[str] | None = None,
    ) -> dict[str, Any]:
        """POST /v1/analyze-tactics. Search policy is server-owned."""
        return await self._post(
            "/v1/analyze-tactics",
            {
                "position": position,
                "objective": objective,
                "candidate_move": candidate_move,
                "comparison_move": comparison_move,
                "mechanism_hypothesis": mechanism_hypothesis,
                "focus_squares": focus_squares,
            },
        )

    async def analyze_strategy(
        self,
        position: dict[str, Any],
        *,
        objective: str = "assess_opportunities",
        candidate_move: str | None = None,
        comparison_move: str | None = None,
        strategic_hypothesis: str | None = None,
        focus_squares: list[str] | None = None,
    ) -> dict[str, Any]:
        """POST /v1/analyze-strategy. Search policy is server-owned."""
        return await self._post(
            "/v1/analyze-strategy",
            {
                "position": position,
                "objective": objective,
                "candidate_move": candidate_move,
                "comparison_move": comparison_move,
                "strategic_hypothesis": strategic_hypothesis,
                "focus_squares": focus_squares,
            },
        )

    async def opening_context(self, body: dict[str, Any]) -> dict[str, Any]:
        """POST /v1/opening-context. Deterministic; no Stockfish."""
        return await self._post("/v1/opening-context", body)

    async def endgame_context(self, body: dict[str, Any]) -> dict[str, Any]:
        """POST /v1/endgame-context. Deterministic technique/recognition package; optional TB."""
        return await self._post("/v1/endgame-context", body)

    async def analyze_endgame(
        self,
        position: dict[str, Any],
        *,
        objective: str,
        candidate_move: str | None = None,
        comparison_move: str | None = None,
        technique_id: str | None = None,
        strategic_hypothesis: str | None = None,
        include_tablebase: bool = True,
    ) -> dict[str, Any]:
        """POST /v1/analyze-endgame. Complex conversion/defense/transition investigation."""
        return await self._post(
            "/v1/analyze-endgame",
            {
                "position": position,
                "objective": objective,
                "candidate_move": candidate_move,
                "comparison_move": comparison_move,
                "technique_id": technique_id,
                "strategic_hypothesis": strategic_hypothesis,
                "include_tablebase": include_tablebase,
            },
        )

    async def tablebase_probe(self, body: dict[str, Any]) -> dict[str, Any]:
        """POST /v1/tablebase-probe. Optional exact endgame evidence; no Stockfish."""
        return await self._post("/v1/tablebase-probe", body)

    async def to_uci(self, position: dict[str, Any], san: str) -> tuple[str | None, str | None]:
        """SAN (as the LLM writes it) -> UCI, decided by the chess API. Returns (uci, None) or (None, reason)."""
        san = san.strip()
        notation = "uci" if _looks_uci(san) else "san"
        data = await self.move(position, san, notation)
        if data.get("legal") and data.get("move"):
            return data["move"]["uci"], None
        reason = (data.get("reason") or {}).get("message") or f"{san} is not a legal move here"
        return None, reason


def _looks_uci(s: str) -> bool:
    return len(s) in (4, 5) and s[0] in "abcdefgh" and s[1] in "12345678" and s[2] in "abcdefgh" and s[3] in "12345678"
