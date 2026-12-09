"""Paired offline classifier replay and capped shadow verification of local development artifacts."""

import argparse
from dataclasses import replace
import json
import pickle
import time
from pathlib import Path

from phase10a1_games import Settings, classify, previous_classifier
import chess.engine
from chess_service.game_analysis.brilliant import assess_brilliant
from chess_service.game_analysis.evidence import CandidateEvidence, PlayedMoveAssessment
from chess_service.game_analysis.report import build_boards_for_plies
from chess_service.game_analysis.classify import _gap_from_assessment
from chess_service.game_analysis.methodology import BRILLIANT_MAX_GAP, DELTA


def shadow_targets(rows, plies):
    targets = []
    for ply, c in rows.items():
        info = c.brilliant
        if not info.get("alternative") or plies[ply].search["depth"] >= 14:
            continue
        reason = info["reasons"][0]
        if reason not in (
            "insufficient_decision_margin",
            "alternative_also_decisive",
            "new_material_offer_with_meaningful_parent_advantage",
        ):
            continue
        margin = info["decision_margin"]
        if abs(margin - DELTA) <= BRILLIANT_MAX_GAP or not plies[ply].search.get(
            "stable"
        ):
            targets.append((abs(margin - DELTA), ply))
    return [ply for _, ply in sorted(targets)]


def shadow(engine, ev, child, board):
    # Diagnostic-only UCI search. Retain the deepest *complete* MultiPV iteration.
    # Raw "last" lines at a node cutoff can belong to different iterations.
    packets = {}
    nodes = 0
    k = min(3, board.legal_moves.count())
    with engine.analysis(
        board, chess.engine.Limit(depth=12, nodes=80_000), multipv=k, game=object()
    ) as stream:
        for info in stream:
            nodes = max(nodes, info.get("nodes", 0))
            if (
                info.get("pv")
                and "score" in info
                and not (info.get("upperbound") or info.get("lowerbound"))
            ):
                packets.setdefault(info["depth"], {})[info["multipv"]] = info
    levels = [
        d
        for d, packet in packets.items()
        if len(packet) == k and d > ev.search["depth"]
    ]
    if not levels:
        return False, "no_deeper_complete_iteration", nodes
    depth = max(levels)
    lines = []
    for rank, x in sorted(packets[depth].items()):
        pv = x["pv"]
        score = x["score"].white()
        wire = {
            "pov": "white",
            "type": "mate" if score.is_mate() else "cp",
            "value": score.mate() if score.is_mate() else score.score(),
        }
        lines.append(
            CandidateEvidence(
                rank, pv[0].uci(), board.san(pv[0]), wire, depth, [m.uci() for m in pv]
            )
        )
    played = next((c for c in lines if c.uci == ev.played_move_uci), None)
    if not played:
        return False, "outside_verified_top_candidates", nodes
    best = lines[0]
    pa = PlayedMoveAssessment(
        "multipv_rank",
        played.uci,
        played.san,
        best.uci,
        best.san,
        played.score,
        best.score,
    )
    checked = replace(
        ev,
        played_assessment=pa,
        candidates=lines,
        search={"depth": depth, "truncated": False, "multipv": k},
        provenance={**ev.provenance, "search_id": "shadow-verification"},
        completeness="complete",
    )
    decision = assess_brilliant(
        checked,
        _gap_from_assessment(checked)[0],
        best.uci == played.uci,
        board,
        child=child,
    )
    return decision["eligible"], decision["reasons"][0], nodes


def verify_rows(engine, rows, plies, boards):
    probes = []
    nodes = 0
    for ply in shadow_targets(rows, plies)[:4]:
        if nodes + 80_000 > 320_000:
            break
        start = time.perf_counter()
        ok, reason, n = shadow(engine, plies[ply], plies.get(ply + 1), boards[ply])
        nodes += n
        probes.append(
            dict(
                ply=ply,
                eligible=ok,
                reason=reason,
                nodes=n,
                calls=1,
                ms=(time.perf_counter() - start) * 1000,
            )
        )
    return probes


def main(directory):
    old = previous_classifier()
    engine = chess.engine.SimpleEngine.popen_uci(Settings.from_env().stockfish_path)
    engine.configure({"Hash": 64, "Threads": 1})
    try:
        for path in sorted(directory.glob("*.pkl")):
            # Only read local artifacts created by phase10a2a_games.py.
            doc, r = pickle.loads(path.read_bytes())
            boards = build_boards_for_plies(doc, r.plies)
            runs = []
            for fn in (old.classify_game, classify.classify_game):
                t = time.perf_counter_ns()
                classes = fn(r.plies, boards=boards)
                runs.append((classes, (time.perf_counter_ns() - t) / 1e6))
            (baseline, old_ms), (rows, new_ms) = runs
            probes = verify_rows(engine, rows, r.plies, boards)
            for p, c in rows.items():
                a = baseline[p]
                assert (a.ordinary, a.great, a.miss, a.book, a.expected_score_loss) == (
                    c.ordinary,
                    c.great,
                    c.miss,
                    c.book,
                    c.expected_score_loss,
                )
            details = []
            for p, c in rows.items():
                ev = r.plies[p]
                if not ev.played_move_uci:
                    continue
                sac = c.sacrifice or {}
                if (
                    sac.get("candidate")
                    or sac.get("status") == "unresolved"
                    or (path.stem.split("-")[-1], p)
                    in {
                        ("italian_tactical", 12),
                        ("morphy_opera", 26),
                        ("immortal_game", 16),
                        ("immortal_game", 30),
                    }
                ):
                    details.append(
                        dict(
                            ply=p,
                            fen=ev.fen,
                            san=ev.played_move_san,
                            sac=sac,
                            decision=c.brilliant,
                            old=baseline[p].primary,
                            new=c.primary,
                            root=[(x.san, x.score) for x in ev.candidates],
                            played=ev.played_assessment.played_score,
                        )
                    )
            print(
                json.dumps(
                    dict(
                        game=path.stem,
                        plies=doc.move_count(),
                        ms=[old_ms, new_ms],
                        shadow=probes,
                        details=details,
                    )
                ),
                flush=True,
            )
    finally:
        engine.quit()


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("directory", type=Path)
    main(parser.parse_args().directory)
