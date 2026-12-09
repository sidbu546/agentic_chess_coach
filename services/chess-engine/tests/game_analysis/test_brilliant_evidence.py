"""Policy controls use real legal material positions, with explicit synthetic engine packets."""

from dataclasses import replace

import chess
import pytest

from chess_service.game_analysis.brilliant import assess_brilliant
from chess_service.game_analysis.classify import classify_ply
from chess_service.game_analysis.evidence import (
    CandidateEvidence,
    PlayedMoveAssessment,
    PlyEvidence,
)
from chess_service.rules.exchange import ExchangeBudget

DEFENSE = "8/3R4/8/8/8/1qk5/8/K7 w - - 0 1"
QUEEN = "4kb1r/p2n1ppp/4q3/4p1B1/4P3/1Q6/PPP2PPP/2KR4 w k - 0 16"
MINOR = "4k3/8/8/1n6/8/8/4N3/4K3 w - - 0 1"


def packet(fen, san, first, second):
    board = chess.Board(fen)
    played = board.parse_san(san)
    alt = next(m for m in board.legal_moves if m != played)

    def row(rank, move, score):
        return CandidateEvidence(
            rank,
            move.uci(),
            board.san(move),
            {"type": score[0], "value": score[1], "pov": "white"},
            14,
        )

    best, other = row(1, played, first), row(2, alt, second)
    pa = PlayedMoveAssessment(
        "multipv_rank", best.uci, best.san, best.uci, best.san, best.score, best.score
    )
    ev = PlyEvidence(
        0,
        None,
        "root",
        {"start_fen": fen, "moves": []},
        fen,
        "white",
        best.uci,
        best.san,
        True,
        best.score,
        [best, other],
        pa,
        {"depth": 14, "truncated": False, "multipv": 2},
        provenance={
            "engine": {"name": "Stockfish", "version": "17.1"},
            "config_id": "c",
            "search_id": "s",
        },
        completeness="complete",
    )
    return ev, board


@pytest.mark.parametrize(
    "fen,move,a,b,eligible,reason",
    [
        (
            DEFENSE,
            "Rd3+",
            ("cp", 0),
            ("cp", -260),
            True,
            "new_material_offer_with_meaningful_parent_advantage",
        ),
        (
            MINOR,
            "Nc3",
            ("cp", 5),
            ("cp", -320),
            True,
            "new_material_offer_with_meaningful_parent_advantage",
        ),
        (
            MINOR,
            "Nc3",
            ("cp", -400),
            ("cp", -600),
            False,
            "resulting_position_not_viable",
        ),
        (MINOR, "Nc3", ("cp", 50), ("cp", 49), False, "insufficient_decision_margin"),
        (QUEEN, "Qb8+", ("mate", 2), ("cp", 1000), False, "alternative_also_decisive"),
        (QUEEN, "Qb8+", ("mate", 2), ("mate", 6), False, "alternative_also_mates"),
        (
            QUEEN,
            "Qb8+",
            ("mate", 2),
            ("cp", 250),
            True,
            "new_material_offer_with_meaningful_parent_advantage",
        ),
    ],
)
def test_objective_policy(fen, move, a, b, eligible, reason):
    ev, board = packet(fen, move, a, b)
    c = classify_ply(ev, board=board)
    assert c.sacrifice["candidate"] and c.brilliant["eligible"] == eligible
    assert c.brilliant["reasons"] == [reason]
    assert (c.primary == "brilliant") == eligible
    assert c.ordinary == "best"


def test_missing_and_incompatible_evidence():
    ev, board = packet(MINOR, "Nc3", ("cp", 10), ("cp", -300))
    for variant in (
        replace(ev, completeness="partial"),
        replace(ev, search={"truncated": True}),
        replace(ev, provenance={}),
        replace(ev, played_assessment=replace(ev.played_assessment, best_score=None)),
        replace(
            ev, played_assessment=replace(ev.played_assessment, kind="root_restricted")
        ),
        replace(ev, candidates=ev.candidates[:1]),
        replace(ev, search={**ev.search, "depth": 15}),
        replace(ev, search={**ev.search, "multipv": 3}),
        replace(ev, search={**ev.search, "root_moves": ["e2c3"]}),
    ):
        out = assess_brilliant(variant, 0, True, board)
        assert (
            not out["eligible"] and out["uncertain"] and out["sacrifice"]["candidate"]
        )
    assert not assess_brilliant(ev, 0, True, chess.Board())["eligible"]
    assert not assess_brilliant(ev, 0, True, board, budget=ExchangeBudget(0))[
        "eligible"
    ]


def test_response_scope_and_child_history():
    ev, board = packet(QUEEN, "Qb8+", ("mate", 2), ("cp", 200))
    after = board.copy()
    after.push_san("Qb8+")
    m = after.parse_san("Nxb8")
    score = {"type": "mate", "value": 1, "pov": "white"}
    cand = CandidateEvidence(1, m.uci(), "Nxb8", score, 14)
    child = replace(
        ev,
        ply=1,
        fen=after.fen(),
        side_to_move="black",
        position={"start_fen": QUEEN, "moves": ["b3b8"]},
        candidates=[cand],
    )
    out = assess_brilliant(ev, 0, True, board, child=child)
    response = out["response"]
    assert (
        response["forced_acceptance"]
        and response["assessment"] == "acceptance_ranked_first"
    )
    assert response["concrete_consequence"]["score"] == score
    wrong = replace(child, position={"start_fen": after.fen(), "moves": []})
    assert (
        assess_brilliant(ev, 0, True, board, child=wrong)["response"]["assessment"]
        == "uninvestigated"
    )


def test_refusal_can_be_best_and_acceptance_inferior():
    ev, board = packet(MINOR, "Nc3", ("cp", 5), ("cp", -320))
    after = board.copy()
    after.push_san("Nc3")
    accept = after.parse_san("Nxc3")
    decline = next(m for m in after.legal_moves if m != accept)
    replies = [
        CandidateEvidence(
            i, m.uci(), after.san(m), {"type": "cp", "pov": "white", "value": v}, 14
        )
        for i, m, v in [(1, decline, 5), (2, accept, 350)]
    ]
    child = replace(
        ev,
        ply=1,
        fen=after.fen(),
        side_to_move="black",
        position={"start_fen": MINOR, "moves": ["e2c3"]},
        candidates=replies,
    )
    out = assess_brilliant(ev, 0, True, board, child=child)
    assert out["eligible"] and not out["response"]["forced_acceptance"]
    assert out["response"]["assessment"] == "observed_acceptance_inferior"


def test_declining_can_save_game_when_acceptance_stalemates():
    board = chess.Board(DEFENSE)
    board.push_san("Rd3+")
    assert len(list(board.legal_moves)) > 1
    board.push_san("Kxd3")
    assert board.is_stalemate()


def test_missing_scores_cannot_promote_or_erase_local_evidence():
    ev, board = packet(MINOR, "Nc3", ("cp", 10), ("cp", -300))
    broken = replace(
        ev, played_assessment=replace(ev.played_assessment, played_score=None)
    )
    result = classify_ply(broken, board=board)
    assert result.primary == "unclassified"
    assert result.sacrifice["candidate"] and not result.brilliant["eligible"]


def test_brilliant_withheld_leaves_great_eligible_independently():
    ev, board = packet(QUEEN, "Qb8+", ("mate", 2), ("cp", 100))
    # Ordinary and Great have their existing inputs, but the root data lack complete provenance.
    result = classify_ply(replace(ev, provenance={}), board=board)
    assert result.primary == "great" and result.ordinary == "best"
    assert result.brilliant["uncertain"]


def test_shadow_limits_apply_across_entire_game(monkeypatch):
    import sys
    from pathlib import Path

    sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "scripts"))
    import phase10a2a_compare as comparison

    monkeypatch.setattr(
        comparison, "shadow_targets", lambda rows, plies: list(range(12))
    )
    monkeypatch.setattr(
        comparison, "shadow", lambda *args: (False, "incomplete", 80_000)
    )
    probes = comparison.verify_rows(
        None, {}, dict.fromkeys(range(12)), dict.fromkeys(range(12))
    )
    assert len(probes) == 4 and sum(p["nodes"] for p in probes) == 320_000


def test_only_legal_interposition_offers_rook_but_cannot_be_brilliant():
    board = chess.Board("7r/8/8/8/8/R7/5k2/7K w - - 0 1")
    assert [board.san(m) for m in board.legal_moves] == ["Rh3"]
    ev, _ = packet(MINOR, "Nc3", ("cp", 0), ("cp", -300))
    ev = replace(
        ev,
        fen=board.fen(),
        position={"start_fen": board.fen(), "moves": []},
        played_move_uci="a3h3",
    )
    out = assess_brilliant(ev, 0, True, board)
    assert out["sacrifice"]["candidate"] and out["reasons"] == ["only_legal_move"]


def test_checkmate_has_no_legal_queen_offer():
    ev, board = packet("7k/8/5KQ1/8/8/8/8/8 w - - 0 1", "Qg7#", ("mate", 1), ("cp", 0))
    result = classify_ply(ev, board=board)
    assert result.sacrifice["effective_material_risk_cp"] == 0
    assert result.sacrifice["exchanges"][0]["after"]["legal_acceptances"] == []
    assert not result.brilliant["eligible"]


def test_meaningful_exchange_sacrifice_with_significant_engine_preference():
    ev, board = packet(
        "7k/8/2p5/3b4/8/8/8/K2R4 w - - 0 1", "Rxd5", ("cp", 100), ("cp", -100)
    )
    result = classify_ply(ev, board=board)
    assert result.sacrifice["effective_material_risk_cp"] == 200
    assert result.primary == "brilliant"
