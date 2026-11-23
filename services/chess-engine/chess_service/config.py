"""Service settings, read from the environment."""
from __future__ import annotations

import os
import pathlib
from dataclasses import dataclass

_REPO_ROOT = pathlib.Path(__file__).resolve().parents[3]
DEFAULT_CONTRACT_PATH = _REPO_ROOT / "packages" / "analysis-schema" / "openapi.yaml"

# Any web app served from this machine, on any port (Vite uses 5173 and moves to the
# next free port when that one is taken).
LOCAL_ORIGIN_REGEX = r"^https?://(localhost|127\.0\.0\.1)(:\d+)?$"


@dataclass(frozen=True)
class Settings:
    host: str = "127.0.0.1"
    port: int = 8064
    contract_path: pathlib.Path = DEFAULT_CONTRACT_PATH
    # Explicit allowed origins. Empty means "local origins only" (LOCAL_ORIGIN_REGEX);
    # ("*",) allows every origin.
    cors_origins: tuple[str, ...] = ()

    @classmethod
    def from_env(cls) -> "Settings":
        origins = tuple(o.strip() for o in os.environ.get("CHESS_CORS_ORIGINS", "").split(",") if o.strip())
        return cls(
            host=os.environ.get("CHESS_HOST", cls.host),
            port=int(os.environ.get("CHESS_PORT", cls.port)),
            contract_path=pathlib.Path(os.environ.get("CHESS_CONTRACT_PATH", DEFAULT_CONTRACT_PATH)),
            cors_origins=origins,
        )
