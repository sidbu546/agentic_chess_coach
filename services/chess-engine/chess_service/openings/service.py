"""Opening-context service assembly for HTTP / coach (Phase 7C)."""
from __future__ import annotations

import time
from typing import Any, Sequence

from .. import SCHEMA_VERSION
from .conceptual_context import QUESTION_PROJECTIONS, conceptual_opening_context
from .contrast import contrast_entries, find_entries_by_name_substr
from .graph import get_graph, replay_sans
from .identity import identify_opening
from .keys import parse_pgn_moves
from .prompt_context import format_prompt_block, prompt_facing_context


def resolve_opening_name(query: str, *, limit: int = 8) -> dict[str, Any]:
    """Deterministic name/alias search — no LLM entity resolution."""
    q = (query or "").strip()
    if not q:
        return {"query": q, "matches": [], "resolved": None, "ambiguous": False}
    hits = find_entries_by_name_substr(q, limit=limit)
    # Prefer exact casefold equality / startswith on family:variation style
    q_cf = q.casefold()
    exact = [h for h in hits if h["name"].casefold() == q_cf]
    strong = exact or [h for h in hits if h["name"].casefold().startswith(q_cf)]
    resolved = (strong[0] if strong else hits[0]) if hits else None
    ambiguous = len(hits) > 1 and not exact
    return {
        "query": q,
        "matches": hits,
        "resolved": resolved,
        "ambiguous": ambiguous and len(strong) != 1,
        "alternatives": hits[1:5] if hits else [],
    }


def _sans_from_position_ref(position: dict[str, Any] | None, graph_sans: Sequence[str] | None) -> list[str] | None:
    if graph_sans is not None:
        return list(graph_sans)
    if not position:
        return None
    # PositionRef carries UCI moves — convert to SAN for opening identity.
    moves = position.get("moves") or []
    if not moves:
        return []
    import chess

    from ..rules.board import IllegalHistoryMove, InvalidFen, build_board

    try:
        board = build_board(position.get("start_fen"), moves)
    except (InvalidFen, IllegalHistoryMove):
        return None
    start = chess.Board(position.get("start_fen") or chess.STARTING_FEN)
    sans: list[str] = []
    for uci in moves:
        move = chess.Move.from_uci(uci)
        sans.append(start.san(move))
        start.push(move)
    _ = board  # validated end position
    return sans


def build_opening_context_response(request: dict[str, Any]) -> dict[str, Any]:
    """Assemble OpeningContextResponse body (no Stockfish / no LLM)."""
    t0 = time.perf_counter()
    graph = get_graph()
    question = request.get("question")
    projection = request.get("projection") or "general_opening_explanation"
    if projection not in QUESTION_PROJECTIONS:
        projection = "general_opening_explanation"
    path = request.get("execution_path") or "conceptual_synthesis"
    include_trajectories = request.get("include_trajectories", True)
    opening_query = (request.get("opening_query") or "").strip() or None
    contrast_query = (request.get("contrast_with") or "").strip() or None
    entry_id = request.get("entry_id")
    contrast_entry_id = request.get("contrast_entry_id")

    position = request.get("position")
    sans_override = request.get("sans")
    if isinstance(sans_override, str):
        sans_override = parse_pgn_moves(sans_override)

    board_sans = _sans_from_position_ref(position, sans_override if not opening_query else None)
    board_state = None
    if board_sans is not None or position:
        try:
            fen = None
            if position and not board_sans:
                from ..rules.board import build_board

                fen = build_board(position.get("start_fen"), position.get("moves") or []).fen()
            board_state = identify_opening(fen=fen, sans=board_sans, graph=graph)
        except Exception:  # noqa: BLE001
            board_state = None

    requested: dict[str, Any] | None = None
    context_sans: list[str] | None = board_sans
    context_fen: str | None = None

    if entry_id:
        entry = graph.get_entry(entry_id)
        if entry:
            context_sans = list(entry.sans)
            requested = {
                "query": opening_query or entry.name,
                "resolved_name": entry.name,
                "eco": entry.eco,
                "entry_id": entry.entry_id,
                "defining_sans": list(entry.sans),
                "source": "entry_id",
            }
    elif opening_query:
        resolved = resolve_opening_name(opening_query)
        hit = resolved.get("resolved")
        requested = {
            "query": opening_query,
            "resolved_name": hit["name"] if hit else None,
            "eco": hit["eco"] if hit else None,
            "entry_id": hit["entry_id"] if hit else None,
            "ambiguous": resolved.get("ambiguous"),
            "alternatives": resolved.get("alternatives") or [],
            "source": "opening_query",
        }
        if hit:
            entry = graph.get_entry(hit["entry_id"])
            if entry:
                context_sans = list(entry.sans)
                requested["defining_sans"] = list(entry.sans)

    # Conceptual package for the *requested* opening (or board if none requested)
    if context_sans is None and context_fen is None:
        context_sans = []  # start position identity
    package = conceptual_opening_context(
        fen=context_fen,
        sans=context_sans,
        question=question or opening_query,
        projection=projection,
        include_trajectories=bool(include_trajectories),
        include_base_7a=False,
        include_dve_compact=True,
    )

    if requested:
        package["requested_opening"] = requested
    if board_state is not None:
        package["board_opening"] = {
            "status": board_state.identity_status,
            "exact": [{"name": h.name, "eco": h.eco, "entry_id": h.entry_id} for h in board_state.exact_identities[:3]],
            "last_historical": (
                {
                    "name": board_state.last_historical_match.name,
                    "eco": board_state.last_historical_match.eco,
                    "entry_id": board_state.last_historical_match.entry_id,
                }
                if board_state.last_historical_match
                else None
            ),
            "position_key": board_state.position_key,
            "coverage": board_state.coverage.kind,
        }
        # Flag when board and requested opening diverge
        if requested and requested.get("entry_id"):
            board_ids = {h.entry_id for h in board_state.exact_identities}
            if board_state.last_historical_match:
                board_ids.add(board_state.last_historical_match.entry_id)
            if requested["entry_id"] not in board_ids:
                package.setdefault("uncertainty", []).append(
                    "Requested opening differs from the current board opening; answer the requested opening."
                )

    contrast_block = None
    if contrast_entry_id or contrast_query:
        left_id = (requested or {}).get("entry_id") or (
            board_state.exact_identities[0].entry_id if board_state and board_state.exact_identities else None
        )
        right = None
        if contrast_entry_id:
            right = contrast_entry_id
        elif contrast_query:
            r = resolve_opening_name(contrast_query)
            right = (r.get("resolved") or {}).get("entry_id")
        if left_id and right and left_id != right:
            try:
                contrast_block = contrast_entries(left_id, right, graph=graph)
                # Strip bulky fingerprints for prompt path — keep peer delta keys
                peer = contrast_block.get("peer_defining_positions") or {}
                contrast_block = {
                    "left_entry_id": left_id,
                    "right_entry_id": right,
                    "stockfish_used": contrast_block.get("stockfish_used", False),
                    "reference": contrast_block.get("reference"),
                    "peer_kind": peer.get("kind"),
                    "piece_map_delta": peer.get("piece_map_delta"),
                    "caution": peer.get("caution") or contrast_block.get("caution"),
                }
                package["contrast"] = contrast_block
            except Exception as exc:  # noqa: BLE001
                package.setdefault("uncertainty", []).append(f"Contrast unavailable: {exc}")

    prompt_ctx = prompt_facing_context(package, path=path)
    prompt_text = format_prompt_block(prompt_ctx)

    needs_investigation = any(
        (c.get("concept") or {}).get("needs_live_investigation") for c in (package.get("concepts") or [])
    ) or path == "active_investigation"

    meta = {
        "llm_calls": 0,
        "stockfish_searches": 0,
        "timing_ms": round((time.perf_counter() - t0) * 1000, 2),
        "package_bytes": package.get("serialized_bytes"),
        "prompt_context_bytes": prompt_ctx.get("serialized_bytes"),
        "projection": projection,
        "execution_path": path,
        "needs_live_investigation": needs_investigation,
        "explorer_used": False,
        "explorer_deferred": True,
    }

    # Deterministic Path A answer when identity-only
    direct_answer = None
    if path == "direct_lookup" or projection == "opening_identification":
        direct_answer = _format_direct_identity_answer(package, requested)

    return {
        "schema_version": SCHEMA_VERSION,
        "package": package,
        "prompt_context": prompt_ctx,
        "prompt_text": prompt_text,
        "direct_answer": direct_answer,
        "name_resolution": resolve_opening_name(opening_query) if opening_query else None,
        "meta": meta,
    }


def _format_direct_identity_answer(package: dict[str, Any], requested: dict[str, Any] | None) -> str:
    if requested and requested.get("resolved_name"):
        eco = requested.get("eco") or "?"
        sans = requested.get("defining_sans") or []
        moves = " ".join(sans) if sans else "(defining moves unavailable)"
        alts = requested.get("alternatives") or []
        text = (
            f"This refers to {requested['resolved_name']} (ECO {eco}). "
            f"Catalog defining sequence: {moves}."
        )
        if requested.get("ambiguous") and alts:
            other = ", ".join(a.get("name", "") for a in alts[:3])
            text += f" Other nearby catalog names: {other}."
        return text
    ident = package.get("identity") or {}
    exact = ident.get("exact") or []
    if exact:
        primary = exact[0]
        others = exact[1:]
        text = f"The position matches {primary.get('name')} (ECO {primary.get('eco')})."
        if others:
            text += " Also compatible: " + "; ".join(f"{o.get('name')} ({o.get('eco')})" for o in others) + "."
        return text
    last = ident.get("last_historical")
    if last:
        return (
            f"No exact named catalog terminal here; last historical catalog match along the path is "
            f"{last.get('name')} (ECO {last.get('eco')}). Coverage: {(ident.get('coverage') or {}).get('kind')}."
        )
    return (
        "No named opening identity in the local catalog for this position. "
        "Absence from the catalog does not prove the position is outside theory."
    )
