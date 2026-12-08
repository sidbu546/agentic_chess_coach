"""Phase 7 — Opening catalog, DVE, and conceptual intelligence."""

from .conceptual_context import conceptual_opening_context, measure_projection_sizes
from .context import opening_context, resolve_entry_ids_by_name
from .contrast import contrast_entries
from .dve import dve_along_entry, dve_from_fen, fingerprint_board
from .graph import get_graph
from .identity import identify_opening
from .knowledge import retrieve_concepts, recognize_structures
from .prompt_context import format_prompt_block, prompt_facing_context
from .service import build_opening_context_response, resolve_opening_name
from .trajectories import retrieve_trajectories

__all__ = [
    "conceptual_opening_context",
    "measure_projection_sizes",
    "opening_context",
    "resolve_entry_ids_by_name",
    "contrast_entries",
    "dve_along_entry",
    "dve_from_fen",
    "fingerprint_board",
    "get_graph",
    "identify_opening",
    "retrieve_concepts",
    "recognize_structures",
    "retrieve_trajectories",
    "prompt_facing_context",
    "format_prompt_block",
    "build_opening_context_response",
    "resolve_opening_name",
]
