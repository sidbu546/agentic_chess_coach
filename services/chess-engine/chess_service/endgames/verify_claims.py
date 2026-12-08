"""Tablebase-backed verification helpers (service layer — not rules)."""
from __future__ import annotations

from typing import Any

import chess

from .service import build_tablebase_probe_response


def _as_position(board: chess.Board) -> dict[str, Any]:
    # Prefer FEN-as-start with empty moves for isolated claim checks.
    return {"start_fen": board.fen(), "moves": []}


def verify_tablebase_claim(board: chess.Board, claim: dict[str, Any]) -> dict[str, Any]:
    """Return verify-result dict for a tablebase claim type."""
    kind = claim["type"]
    position = _as_position(board)

    if kind == "tablebase_wdl":
        resp = build_tablebase_probe_response({"position": position, "include_moves": False})
        if resp.get("probe_status") != "ok" or resp.get("raw_outcome", {}).get("wdl") is None:
            return {
                "verdict": "unverifiable",
                "reason": f"tablebase probe unavailable ({resp.get('probe_status')}: {resp.get('failure')})",
                "tablebase": {
                    "probe_status": resp.get("probe_status"),
                    "provider": resp.get("provider"),
                    "limitations": resp.get("limitations"),
                },
            }
        got = int(resp["raw_outcome"]["wdl"])
        want = int(claim["wdl"])
        perspective = claim.get("perspective", "side_to_move")
        if perspective != "side_to_move":
            return {"verdict": "unverifiable", "reason": "only side_to_move perspective is supported in Phase 8A"}
        ok = got == want
        return {
            "verdict": "supported" if ok else "refuted",
            "reason": f"tablebase WDL={got} (provider={resp.get('provider')}, license={resp.get('normalized_outcome', {}).get('claim_license')})",
            "tablebase": {
                "raw_outcome": resp.get("raw_outcome"),
                "normalized_outcome": resp.get("normalized_outcome"),
                "provider": resp.get("provider"),
                "evidence_id": (resp.get("provenance") or {}).get("evidence_id"),
            },
        }

    if kind in {"outcome_preserving_move", "outcome_worsening_move"}:
        move = claim["move"]
        # Prefer a full provider move list (especially remote) so we do not N-probe children
        # with a mock that ignores side-to-move. Fall back to subset compare if needed.
        resp = build_tablebase_probe_response({"position": position, "include_moves": True})
        if resp.get("raw_outcome", {}).get("wdl") is None:
            return {
                "verdict": "unverifiable",
                "reason": f"root tablebase outcome unavailable ({resp.get('probe_status')})",
                "tablebase": {"probe_status": resp.get("probe_status"), "provider": resp.get("provider")},
            }
        entries = [m for m in resp.get("moves") or [] if m.get("uci") == move]
        if not entries:
            # Subset child probe for the single candidate.
            resp = build_tablebase_probe_response(
                {"position": position, "include_moves": True, "moves": [move], "compare_only": True}
            )
            entries = [m for m in resp.get("moves") or [] if m.get("uci") == move]
        if not entries:
            return {"verdict": "unverifiable", "reason": f"no move evidence for {move}"}
        entry = entries[0]
        if not entry.get("legal", True):
            return {"verdict": "refuted", "reason": f"{move} is not legal"}
        rel = entry.get("relation_to_root")
        if rel in {None, "unavailable", "uncertain"}:
            return {
                "verdict": "unverifiable",
                "reason": f"move relation unavailable ({rel})",
                "tablebase": {"move": entry, "completeness": resp.get("completeness")},
            }
        if kind == "outcome_preserving_move":
            ok = rel == "preserves"
            return {
                "verdict": "supported" if ok else "refuted",
                "reason": f"relation={rel} root_player_class={entry.get('root_player_outcome_class')}",
                "tablebase": {"move": entry, "provider": resp.get("provider"), "completeness": resp.get("completeness")},
            }
        ok = rel == "worsens"
        return {
            "verdict": "supported" if ok else "refuted",
            "reason": f"relation={rel} root_player_class={entry.get('root_player_outcome_class')}",
            "tablebase": {"move": entry, "provider": resp.get("provider"), "completeness": resp.get("completeness")},
        }

    if kind == "tablebase_unique_winning_move":
        move = claim["move"]
        resp = build_tablebase_probe_response({"position": position, "include_moves": True})
        unique = resp.get("unique_winning_move")
        if unique is None:
            return {
                "verdict": "unverifiable",
                "reason": "cannot license uniqueness without complete compatible classification of all legal moves",
                "tablebase": {"completeness": resp.get("completeness"), "unique_winning_move": unique},
            }
        if not unique:
            return {
                "verdict": "refuted",
                "reason": "multiple or zero outcome-preserving wins under complete classification",
                "tablebase": {"completeness": resp.get("completeness"), "moves": resp.get("moves")},
            }
        winners = [
            m
            for m in resp.get("moves") or []
            if m.get("relation_to_root") == "preserves" and m.get("root_player_outcome_class") == "win"
        ]
        ok = len(winners) == 1 and winners[0].get("uci") == move
        return {
            "verdict": "supported" if ok else "refuted",
            "reason": f"unique winning move={winners[0].get('uci') if winners else None}",
            "tablebase": {"winners": winners, "completeness": resp.get("completeness")},
        }

    return {"verdict": "unverifiable", "reason": f"unknown tablebase claim type {kind}"}
