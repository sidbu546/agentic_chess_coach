"""Phase 8E.1: canonical system prompt contracts."""
from __future__ import annotations

import asyncio

from coach.prompts import (
    CLAIM_TYPES,
    DEPTH_GUIDE,
    LEVEL_GUIDE,
    _CLAIM_DOCS,
    claim_contract_block,
    revision_request,
    system_prompt,
)
from coach.verification import ClaimChecker


def test_system_prompt_contains_canonical_pillars():
    text = system_prompt("intermediate", "normal")
    assert "Reason freely. Investigate selectively. Verify concrete conclusions." in text
    assert "displayed board is a default reference" in text
    assert "non-forced" in text or "not proof of forced mate" in text
    assert "Never mention engines" in text
    assert "position_id" in text
    # Domain manuals should not dominate the general prompt
    assert "Lucena/Philidor" not in text


def test_level_and_depth_are_preferences():
    assert "Prefer a concise" in DEPTH_GUIDE["short"]
    assert "deeper explanation" in DEPTH_GUIDE["detailed"]
    assert "Avoid unnecessary engine evaluations" in LEVEL_GUIDE["beginner"]


def test_claim_docs_cover_all_types_including_tablebase():
    for t in CLAIM_TYPES:
        assert t in _CLAIM_DOCS
    assert "tablebase_wdl" in claim_contract_block()
    assert "outcome_preserving_move" in claim_contract_block()


def test_revision_policy_forbids_prose_concealment():
    msg = revision_request(['"White is up a rook": refuted - material equal'])
    assert "visible explanation" in msg or "visible" in msg.lower()
    assert "conceal" in msg.lower()
    assert "position references" in msg.lower()


def test_claim_checker_rejects_active_alias():
    class Dummy:
        pass

    checker = ClaimChecker(
        Dummy(),  # type: ignore[arg-type]
        {"start_fen": "S", "moves": []},
        {"depth": 8},
        resolve_root=lambda pid: {"start_fen": "S", "moves": []},
    )

    async def run():
        out = await checker.check(
            [{"text": "Nf3 is legal", "type": "legal_move", "move": "Nf3", "position_id": "active"}]
        )
        assert out[0].result["verdict"] == "unverifiable"
        assert "active" in out[0].result["reason"]

    asyncio.run(run())
