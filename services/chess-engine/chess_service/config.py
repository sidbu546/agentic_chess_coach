"""Service settings, read from the environment."""
from __future__ import annotations

import os
import pathlib
from dataclasses import dataclass

_REPO_ROOT = pathlib.Path(__file__).resolve().parents[3]
_SERVICE_ROOT = pathlib.Path(__file__).resolve().parents[1]
DEFAULT_CONTRACT_PATH = _REPO_ROOT / "packages" / "analysis-schema" / "openapi.yaml"

# Bundled binary locations used when STOCKFISH_PATH is unset (local + CI unpack into third_party/).
_BUNDLED_CANDIDATES = (
    _SERVICE_ROOT / "third_party" / "stockfish" / "stockfish-macos-m1-apple-silicon",
    _SERVICE_ROOT / "third_party" / "stockfish" / "stockfish-ubuntu-x86-64-avx2",
    _SERVICE_ROOT / "third_party" / "stockfish" / "stockfish-ubuntu-x86-64",
)

# Pin: fixtures and CI use Stockfish 17.1.
EXPECTED_ENGINE_VERSION = "17.1"

# Any web app served from this machine, on any port (Vite uses 5173 and moves to the
# next free port when that one is taken).
LOCAL_ORIGIN_REGEX = r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$"


def resolve_stockfish_path(explicit: str | None = None) -> str | None:
    """Return a Stockfish binary path, or None if none is configured/found."""
    if explicit:
        return explicit
    env = os.environ.get("STOCKFISH_PATH", "").strip()
    if env:
        return env
    for path in _BUNDLED_CANDIDATES:
        if path.is_file():
            return str(path)
    # Fall back to PATH.
    import shutil
    found = shutil.which("stockfish")
    return found


@dataclass(frozen=True)
class Settings:
    host: str = "127.0.0.1"
    port: int = 8064
    contract_path: pathlib.Path = DEFAULT_CONTRACT_PATH
    # Explicit allowed origins. Empty means "local origins only" (LOCAL_ORIGIN_REGEX);
    # ("*",) allows every origin.
    cors_origins: tuple[str, ...] = ()
    stockfish_path: str | None = None
    engine_threads: int = 1
    engine_hash_mb: int = 64
    engine_hard_timeout_s: float = 30.0
    engine_cache_size: int = 256
    # Dedicated interactive analyser (UI live search). Isolated from the FIFO pool.
    interactive_threads: int = 1
    interactive_hash_mb: int = 64
    # When True, refuse to start if the binary's reported version is not 17.1.
    require_stockfish_17_1: bool = True

    @classmethod
    def from_env(cls) -> "Settings":
        origins = tuple(o.strip() for o in os.environ.get("CHESS_CORS_ORIGINS", "").split(",") if o.strip())
        path = resolve_stockfish_path()
        require = os.environ.get("CHESS_REQUIRE_STOCKFISH_17_1", "1") not in ("0", "false", "False")
        return cls(
            host=os.environ.get("CHESS_HOST", cls.host),
            port=int(os.environ.get("CHESS_PORT", cls.port)),
            contract_path=pathlib.Path(os.environ.get("CHESS_CONTRACT_PATH", DEFAULT_CONTRACT_PATH)),
            cors_origins=origins,
            stockfish_path=path,
            engine_threads=int(os.environ.get("CHESS_ENGINE_THREADS", cls.engine_threads)),
            engine_hash_mb=int(os.environ.get("CHESS_ENGINE_HASH_MB", cls.engine_hash_mb)),
            engine_hard_timeout_s=float(os.environ.get("CHESS_ENGINE_HARD_TIMEOUT_S", cls.engine_hard_timeout_s)),
            engine_cache_size=int(os.environ.get("CHESS_ENGINE_CACHE_SIZE", cls.engine_cache_size)),
            interactive_threads=int(os.environ.get("CHESS_INTERACTIVE_THREADS", cls.interactive_threads)),
            interactive_hash_mb=int(os.environ.get("CHESS_INTERACTIVE_HASH_MB", cls.interactive_hash_mb)),
            require_stockfish_17_1=require,
        )
