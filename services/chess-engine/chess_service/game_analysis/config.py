"""Analysis configuration for full-game jobs (identity + search policy)."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any, Literal

from .identity import config_id_for

SearchOrder = Literal["forward", "reverse"]


@dataclass(frozen=True)
class AnalysisConfig:
    """Deterministic search settings for a full-game job.

    Stage 1 uses bounded MultiPV via the shared EnginePool (FIFO with coach).
    Stage 2 selectively deepens a capped subset of plies.
    """

    stage1_depth: int = 14
    stage1_multipv: int = 3
    stage2_depth: int = 18
    stage2_multipv: int = 3
    stage2_max_positions: int = 12
    search_order: SearchOrder = "forward"
    include_opening_context: bool = True
    include_endgame_context: bool = True
    # Centipawn gap (parent MultiPV best vs played, when comparable) that marks deepen.
    deepen_cp_threshold: int = 80
    # Also deepen when the played move is absent from stage-1 MultiPV.
    deepen_if_played_missing: bool = True

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)

    @property
    def config_id(self) -> str:
        return config_id_for(self.as_dict())


DEFAULT_ANALYSIS_CONFIG = AnalysisConfig()


def config_from_request(raw: dict[str, Any] | None) -> AnalysisConfig:
    raw = raw or {}
    base = DEFAULT_ANALYSIS_CONFIG.as_dict()
    for key in base:
        if key in raw and raw[key] is not None:
            base[key] = raw[key]
    order = str(base.get("search_order") or "forward")
    if order not in ("forward", "reverse"):
        order = "forward"
    base["search_order"] = order
    base["stage1_depth"] = max(6, min(30, int(base["stage1_depth"])))
    base["stage1_multipv"] = max(1, min(5, int(base["stage1_multipv"])))
    base["stage2_depth"] = max(base["stage1_depth"], min(40, int(base["stage2_depth"])))
    base["stage2_multipv"] = max(1, min(5, int(base["stage2_multipv"])))
    base["stage2_max_positions"] = max(0, min(64, int(base["stage2_max_positions"])))
    base["deepen_cp_threshold"] = max(20, min(500, int(base["deepen_cp_threshold"])))
    return AnalysisConfig(**base)
