"""Short illustrative endgame trajectories (Phase 8B).

Every move validated by legal replay. Labels reflect actual evidence —
not complete winning procedures from one sample.
"""
from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any, Literal

import chess

TrajectoryLabel = Literal[
    "illustrative_teaching",
    "canonical_theoretical",
    "tablebase_outcome_preserving",
    "engine_supported",
    "sampled_defensive_response",
    "forced_sequence",
]


@dataclass
class EndgameTrajectory:
    id: str
    start_fen: str
    moves_uci: list[str]
    label: TrajectoryLabel
    title: str
    technique_id: str | None = None
    stops_at_milestone: str | None = None
    alternative_defense_uci: list[str] | None = None
    notes: str = ""
    provenance: dict[str, Any] = field(default_factory=dict)

    def to_wire(self) -> dict[str, Any]:
        return asdict(self)


TRAJECTORIES: list[EndgameTrajectory] = [
    EndgameTrajectory(
        id="traj_kqk_restrict",
        start_fen="4k3/8/8/8/8/4K3/8/7Q w - - 0 1",
        moves_uci=["h1e4", "e8d8", "e4d4"],
        label="illustrative_teaching",
        title="Queen approaches to cut ranks",
        technique_id="kq_mate",
        stops_at_milestone="restrict_king",
        notes="Illustrative only — not a complete forced mate line.",
        provenance={"type": "independently_checked_example"},
    ),
    EndgameTrajectory(
        id="traj_krk_cutoff",
        start_fen="4k3/8/8/8/8/4K3/8/R7 w - - 0 1",
        moves_uci=["a1a7", "e8d8", "e3d4"],
        label="illustrative_teaching",
        title="Rook cutoff then king approach sketch",
        technique_id="kr_mate",
        stops_at_milestone="rook_cutoff",
        notes="Sampled teaching line; not exhaustive.",
        provenance={"type": "independently_checked_example"},
    ),
    EndgameTrajectory(
        id="traj_lucena_bridge",
        start_fen="1K1k4/1P6/8/8/8/8/r7/2R5 w - - 0 1",
        moves_uci=["c1c4", "a2a1", "c4d4"],
        label="illustrative_teaching",
        title="Bridge-building sketch (not complete proof)",
        technique_id="lucena",
        stops_at_milestone="shelter",
        alternative_defense_uci=["a2h2"],
        notes=(
            "Illustrative bridge idea. Not claimed forced or TB-preserving until verified. "
            "Alternative defense sample included for teaching contrast."
        ),
        provenance={"type": "established_conceptual"},
    ),
]


def validate_trajectory(traj: EndgameTrajectory) -> list[str]:
    errors: list[str] = []
    board = chess.Board(traj.start_fen)
    for i, uci in enumerate(traj.moves_uci):
        try:
            move = chess.Move.from_uci(uci)
        except ValueError:
            errors.append(f"{traj.id} move[{i}] invalid uci {uci}")
            break
        if move not in board.legal_moves:
            errors.append(f"{traj.id} move[{i}] {uci} illegal in {board.fen()}")
            break
        board.push(move)
    if traj.alternative_defense_uci:
        b2 = chess.Board(traj.start_fen)
        # Apply first move if white line, then try alt — keep simple: validate alt from start if Black to move after 0
        # For teaching, validate alt as a legal first move for the side that would answer
        if traj.moves_uci:
            first = chess.Move.from_uci(traj.moves_uci[0])
            if first in b2.legal_moves:
                b2.push(first)
        for j, uci in enumerate(traj.alternative_defense_uci):
            try:
                mv = chess.Move.from_uci(uci)
            except ValueError:
                errors.append(f"{traj.id} alt[{j}] bad uci")
                break
            if mv not in b2.legal_moves:
                errors.append(f"{traj.id} alt[{j}] {uci} illegal in {b2.fen()}")
                break
            b2.push(mv)
            break  # only need first alt ply validated as sample
    return errors


def validate_all_trajectories() -> list[str]:
    out: list[str] = []
    for t in TRAJECTORIES:
        out.extend(validate_trajectory(t))
    return out


def get_trajectory(trajectory_id: str) -> EndgameTrajectory | None:
    for t in TRAJECTORIES:
        if t.id == trajectory_id:
            return t
    return None


def trajectories_for_technique(technique_id: str) -> list[EndgameTrajectory]:
    return [t for t in TRAJECTORIES if t.technique_id == technique_id]
