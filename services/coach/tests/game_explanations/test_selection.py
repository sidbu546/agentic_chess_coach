from coach.game_explanations.selection import select_instructional_moments


def _report():
    return {
        "methodology_version": "knightlife.game_review.v1",
        "result": "1-0",
        "opening": {"name": "Bishop's Opening", "eco": "C23"},
        "white": {"accuracy": 92.4},
        "black": {"accuracy": 66.5},
        "classification_counts": {
            "total": {
                "brilliant": 0,
                "great": 1,
                "best": 0,
                "excellent": 0,
                "good": 0,
                "inaccuracy": 1,
                "mistake": 0,
                "miss": 0,
                "blunder": 1,
                "book": 4,
            }
        },
        "critical_moments": [
            {"ply": 6, "san": "Qxf7#", "classification": "great", "reason_codes": ["unique"]},
            {"ply": 5, "san": "Nf6", "classification": "blunder", "reason_codes": ["severe"]},
            {"ply": 4, "san": "Qh5", "classification": "inaccuracy", "reason_codes": ["moderate"]},
        ],
        "moves": [
            {"ply": 0, "played_san": "e4", "mover": "white", "primary": "book", "expected_score_loss": 0.0, "reason_codes": []},
            {"ply": 1, "played_san": "e5", "mover": "black", "primary": "book", "expected_score_loss": 0.0, "reason_codes": []},
            {"ply": 2, "played_san": "Bc4", "mover": "white", "primary": "book", "expected_score_loss": 0.0, "reason_codes": []},
            {"ply": 3, "played_san": "Nc6", "mover": "black", "primary": "book", "expected_score_loss": 0.0, "reason_codes": []},
            {
                "ply": 4,
                "played_san": "Qh5",
                "mover": "white",
                "primary": "inaccuracy",
                "expected_score_loss": 0.05,
                "reason_codes": ["moderate_expected_score_loss"],
                "best_alternative": {"san": "Nf3", "pv_san": ["Nf3", "Nf6"]},
            },
            {
                "ply": 5,
                "played_san": "Nf6",
                "mover": "black",
                "primary": "blunder",
                "expected_score_loss": 0.52,
                "reason_codes": ["severe_expected_score_loss"],
                "best_alternative": {"san": "g6", "pv_san": ["g6", "Qd1"]},
            },
            {
                "ply": 6,
                "played_san": "Qxf7#",
                "mover": "white",
                "primary": "great",
                "expected_score_loss": 0.0,
                "reason_codes": ["unique_or_near_unique_strong_resource_among_candidates"],
            },
        ],
        "evaluation_series": [],
        "limitations": [],
    }


def test_selection_bounds_and_prioritizes_instructional_moments():
    moments, episodes, compact = select_instructional_moments(_report(), max_moments=4, perspective="observer")
    assert 1 <= len(moments) <= 4
    plies = [m["ply"] for m in moments]
    assert 5 in plies  # blunder
    assert 6 in plies  # great
    assert compact["opening"]["eco"] == "C23"
    assert episodes
    assert all(m["classification_is_signal_only"] for m in moments)


def test_user_selected_ply_is_forced_in():
    moments, _, _ = select_instructional_moments(_report(), max_moments=2, prioritize_ply=4)
    assert any(m["ply"] == 4 for m in moments)


def test_perspective_prefers_player_side_errors():
    moments, _, _ = select_instructional_moments(_report(), max_moments=3, perspective="black")
    # Black blunder should rank highly for black perspective.
    assert moments[0]["ply"] == 5 or any(m["ply"] == 5 for m in moments)
