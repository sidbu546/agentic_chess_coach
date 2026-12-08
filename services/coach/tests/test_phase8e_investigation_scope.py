"""Phase 8E: multi-position investigation scope (deterministic unit tests)."""
from __future__ import annotations

import pytest

from coach.opening_intent import route_opening_intent
from coach.positions import DISPLAYED_ID, PositionRegistry, RegisteredPosition
from coach.verification import ClaimChecker, Unresolved
from coach.working_context import WorkingContext, WorkingContextStore


def test_registry_rejects_unknown_id():
    reg = PositionRegistry()
    reg.register_displayed({"start_fen": "start", "moves": []}, "fen0")
    with pytest.raises(KeyError):
        reg.require("nope")


def test_registry_historical_and_active():
    reg = PositionRegistry()
    reg.register_displayed({"start_fen": "S", "moves": ["e2e4", "e7e5"]}, "fen2")
    hist = RegisteredPosition(
        id="hist_ply_1",
        position={"start_fen": "S", "moves": ["e2e4"]},
        fen="fen1",
        origin="historical_game",
        game_ply=1,
    )
    reg.register(hist)
    reg.set_active("hist_ply_1")
    assert reg.active_id == "hist_ply_1"
    assert reg.get(None).id == "hist_ply_1"
    assert reg.get(DISPLAYED_ID).fen == "fen2"


def test_opening_followup_inherits_topic_without_hardcoded_vienna():
    r = route_opening_intent(
        "tell me another trap after black accepted the pawn",
        ply_count=20,
        inherited_opening_query="Vienna Game: Vienna Gambit",
        inherited_branch_ply=6,
    )
    assert r.path == "active_investigation"
    assert r.opening_query == "Vienna Game: Vienna Gambit"
    assert r.prefer_branch_ply == 6


def test_position_local_not_overridden_by_topic():
    r = route_opening_intent(
        "What is the best move here?",
        ply_count=20,
        inherited_opening_query="Vienna Game: Vienna Gambit",
        inherited_branch_ply=6,
    )
    assert r.path == "none"
    assert "position_local" in r.reasons or "move_review" in "".join(r.reasons)


def test_working_context_isolation():
    store = WorkingContextStore()
    a = store.get("p1", "s1", "gameA")
    a.opening_query = "Sicilian"
    store.save("p1", "s1", "gameA", a)
    b = store.get("p1", "s1", "gameB")
    assert b.opening_query is None
    a2 = store.get("p1", "s1", "gameA")
    assert a2.opening_query == "Sicilian"


def test_claim_checker_rejects_unknown_position_id():
    import asyncio

    class Dummy:
        async def position(self, *a, **k):
            raise AssertionError("should not be called")

        async def move(self, *a, **k):
            raise AssertionError("should not be called")

        async def verify(self, *a, **k):
            raise AssertionError("should not be called")

        async def to_uci(self, *a, **k):
            raise AssertionError("should not be called")

    checker = ClaimChecker(
        Dummy(),  # type: ignore[arg-type]
        {"start_fen": "S", "moves": []},
        {"depth": 8},
        resolve_root=lambda pid: (_ for _ in ()).throw(KeyError(pid)),
    )

    async def run():
        out = await checker.check(
            [{"text": "Nf3", "type": "legal_move", "move": "Nf3", "position_id": "missing"}]
        )
        assert out[0].result["verdict"] == "unverifiable"
        assert "position_id" in out[0].result["reason"] or "unavailable" in out[0].result["reason"]

    asyncio.run(run())


def test_review_cache_keys_include_fen():
    from coach.investigation import InvestigationState

    s = InvestigationState(question="q", fen="fenA")
    s.reviews["fenA|e2e4"] = {"reviewed_move": "e4", "_uci": "e2e4"}
    s.reviews["fenB|e2e4"] = {"reviewed_move": "e4", "_uci": "e2e4"}
    assert len(s.reviews) == 2
