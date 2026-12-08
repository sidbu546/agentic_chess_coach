"""Optional remote Lichess tablebase client (stdlib urllib; explicitly enabled)."""
from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

import chess

from ..cache import GLOBAL_TB_CACHE
from ..types import RawOutcome
from .base import ProviderProbeResult

DEFAULT_ENDPOINT = "https://tablebase.lichess.ovh/standard"
DEFAULT_UA = "Think64-chess-coach/phase8a (tablebase-probe; contact: local-dev)"

# Map Lichess categories to Syzygy-like WDL when exact; leave uncertain otherwise.
_CATEGORY_WDL: dict[str, int | None] = {
    "win": 2,
    "cursed-win": 1,
    "draw": 0,
    "blessed-loss": -1,
    "loss": -2,
    # Uncertain / rounded — do not coerce to unconditional ±2.
    "syzygy-win": None,
    "syzygy-loss": None,
    "maybe-win": None,
    "maybe-loss": None,
    "unknown": None,
}


def fen_for_lichess(board: chess.Board) -> str:
    return board.fen().replace(" ", "_")


def _remote_cache_key(fen: str, endpoint: str) -> str:
    # Preserve full FEN fields — remote results may depend on halfmove.
    return f"lichess|{endpoint}|{fen}"


class RemoteLichessProvider:
    name = "lichess"

    def __init__(
        self,
        *,
        enabled: bool = False,
        endpoint: str = DEFAULT_ENDPOINT,
        timeout_s: float = 2.5,
        user_agent: str = DEFAULT_UA,
        opener: Any | None = None,
    ):
        self.enabled = enabled
        self.endpoint = endpoint.rstrip("/")
        self.timeout_s = timeout_s
        self.user_agent = user_agent
        self._opener = opener  # injectable for tests
        self._last_rate_limited_at: float | None = None

    def configured(self) -> bool:
        return bool(self.enabled)

    def probe(self, board: chess.Board) -> ProviderProbeResult:
        if not self.enabled:
            return ProviderProbeResult(
                ok=False,
                provider=self.name,
                coverage="not_configured",
                failure="remote_disabled",
                limitations=["Remote Lichess tablebase disabled (set CHESS_TABLEBASE_REMOTE=1)."],
            )
        if self._last_rate_limited_at is not None and (time.time() - self._last_rate_limited_at) < 60:
            return ProviderProbeResult(
                ok=False,
                provider=self.name,
                coverage="unknown",
                failure="rate_limited_cooldown",
                limitations=["Skipping remote probe during rate-limit cooldown (≤60s)."],
            )

        fen = board.fen()
        key = _remote_cache_key(fen, self.endpoint)
        cached = GLOBAL_TB_CACHE.get(key)
        if cached is not None:
            raw = RawOutcome(**cached["raw"])
            return ProviderProbeResult(
                ok=bool(cached.get("ok")),
                provider=self.name,
                raw=raw,
                coverage=cached.get("coverage", "remote_only"),
                failure=cached.get("failure"),
                limitations=list(cached.get("limitations") or []),
                moves=list(cached.get("moves") or []),
                latency_ms=0.0,
                cache_hit=True,
                provenance={"cache_key": key, "source": "memory_cache"},
            )

        url = f"{self.endpoint}?fen={urllib.parse.quote(fen_for_lichess(board))}"
        req = urllib.request.Request(url, headers={"User-Agent": self.user_agent, "Accept": "application/json"})
        t0 = time.perf_counter()
        try:
            if self._opener is not None:
                body, status, headers = self._opener(req, timeout=self.timeout_s)
            else:
                with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
                    status = getattr(resp, "status", 200)
                    headers = {k.lower(): v for k, v in resp.headers.items()}
                    body = resp.read()
            if status == 429:
                self._last_rate_limited_at = time.time()
                retry_after = headers.get("retry-after")
                return ProviderProbeResult(
                    ok=False,
                    provider=self.name,
                    coverage="unknown",
                    failure="rate_limited",
                    limitations=[
                        "Lichess tablebase rate-limited (HTTP 429).",
                        f"retry_after={retry_after}" if retry_after else "Wait before retrying; no tight retry loop.",
                    ],
                    latency_ms=round((time.perf_counter() - t0) * 1000, 3),
                )
            if status >= 400:
                return ProviderProbeResult(
                    ok=False,
                    provider=self.name,
                    coverage="unknown",
                    failure=f"http_{status}",
                    limitations=[f"Remote tablebase HTTP {status}."],
                    latency_ms=round((time.perf_counter() - t0) * 1000, 3),
                )
            data = json.loads(body.decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if exc.code == 429:
                self._last_rate_limited_at = time.time()
            return ProviderProbeResult(
                ok=False,
                provider=self.name,
                coverage="unknown",
                failure=f"http_{exc.code}",
                limitations=[f"Remote tablebase HTTP error: {exc}"],
                latency_ms=round((time.perf_counter() - t0) * 1000, 3),
            )
        except urllib.error.URLError as exc:
            return ProviderProbeResult(
                ok=False,
                provider=self.name,
                coverage="unknown",
                failure="timeout_or_network",
                limitations=[f"Remote tablebase network/timeout: {exc}"],
                latency_ms=round((time.perf_counter() - t0) * 1000, 3),
            )
        except (TimeoutError, json.JSONDecodeError, UnicodeDecodeError, ValueError) as exc:
            return ProviderProbeResult(
                ok=False,
                provider=self.name,
                coverage="unknown",
                failure="malformed_or_timeout",
                limitations=[f"Remote tablebase response invalid: {exc}"],
                latency_ms=round((time.perf_counter() - t0) * 1000, 3),
            )

        return self._parse_payload(data, key=key, latency_ms=round((time.perf_counter() - t0) * 1000, 3))

    def _parse_payload(self, data: Any, *, key: str, latency_ms: float) -> ProviderProbeResult:
        if not isinstance(data, dict) or "category" not in data or "moves" not in data:
            return ProviderProbeResult(
                ok=False,
                provider=self.name,
                coverage="unknown",
                failure="schema_invalid",
                limitations=["Remote payload missing required category/moves fields."],
                latency_ms=latency_ms,
            )
        category = data.get("category")
        if not isinstance(category, str):
            return ProviderProbeResult(
                ok=False,
                provider=self.name,
                coverage="unknown",
                failure="schema_invalid",
                limitations=["Remote category must be a string."],
                latency_ms=latency_ms,
            )

        wdl = _CATEGORY_WDL.get(category)
        limitations = [
            "Remote Lichess tablebase evidence; rate-limited public API.",
            "Uncertain categories (maybe-*/syzygy-*) are not mapped to unconditional WDL.",
            "DTZ is not DTM; DTM present only when provider returns it (typically ≤6 pieces).",
        ]
        uncertain = category in {"syzygy-win", "syzygy-loss", "maybe-win", "maybe-loss", "unknown"}
        dtz = data.get("dtz")
        precise_dtz = data.get("precise_dtz")
        dtm = data.get("dtm")
        # Distinguish missing metrics from zero.
        if "dtz" not in data:
            dtz = None
            limitations.append("DTZ metric absent from provider response.")
        if "precise_dtz" not in data:
            precise_dtz = None
        if "dtm" not in data:
            dtm = None

        raw = RawOutcome(
            wdl=wdl,
            dtz=dtz if isinstance(dtz, int) else None,
            precise_dtz=precise_dtz if isinstance(precise_dtz, int) else None,
            dtm=dtm if isinstance(dtm, int) else None,
            category=category,
            dtz_rounded=True if precise_dtz is None and isinstance(dtz, int) else False if isinstance(precise_dtz, int) else None,
        )
        moves = data.get("moves") if isinstance(data.get("moves"), list) else []
        ok = category != "unknown"
        coverage = "remote_only"
        failure = None
        if uncertain or wdl is None:
            failure = "uncertain_category" if uncertain else ("unknown" if category == "unknown" else None)
            if uncertain:
                limitations.append(f"Provider category '{category}' is not an unconditional exact WDL.")

        result = ProviderProbeResult(
            ok=ok and (wdl is not None or uncertain),
            provider=self.name,
            raw=raw,
            coverage=coverage,
            failure=failure,
            limitations=limitations,
            moves=[m for m in moves if isinstance(m, dict)],
            latency_ms=latency_ms,
            provenance={"endpoint": self.endpoint, "cache_key": key},
        )
        GLOBAL_TB_CACHE.put(
            key,
            {
                "ok": result.ok,
                "raw": raw.to_wire(),
                "coverage": coverage,
                "failure": failure,
                "limitations": limitations,
                "moves": result.moves,
            },
        )
        return result
