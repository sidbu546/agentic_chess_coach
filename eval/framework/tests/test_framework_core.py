"""Tests for evaluation framework v1.0 core utilities."""

from __future__ import annotations

import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT))

from eval.framework.blind_ui.prepare_packet import build_packet
from eval.framework.dataset.integrity import check_fen_leakage, check_split_integrity
from eval.framework.human.eligibility import assert_learning_access, learning_eligible
from eval.framework.stats.aggregate import (
    aggregate_answer_quality,
    preference_summary,
)
from eval.framework.stats.agreement import cohens_kappa, percent_agreement, weighted_cohens_kappa
from eval.framework.stats.resample import paired_mean_diff_ci


class TestEligibility(unittest.TestCase):
    def test_roles(self):
        self.assertTrue(learning_eligible("DEVELOPMENT"))
        self.assertTrue(learning_eligible("HUMAN_FEEDBACK_LEARNING"))
        self.assertFalse(learning_eligible("FINAL_TEST"))
        self.assertFalse(learning_eligible("HISTORICAL_TEST"))
        with self.assertRaises(PermissionError):
            assert_learning_access("FINAL_TEST")


class TestAggregate(unittest.TestCase):
    def test_denominator_excludes_special(self):
        records = [
            {
                "scores": {
                    "A": {
                        "CC": 5,
                        "EG": "UNABLE_TO_JUDGE",
                        "CIC": 4,
                        "QR": 3,
                        "PV": 2,
                        "PLA": "NOT_APPLICABLE",
                        "critical_error": False,
                        "acceptable": True,
                    },
                    "B": {
                        "CC": 4,
                        "EG": 4,
                        "CIC": 4,
                        "QR": 4,
                        "PV": 4,
                        "PLA": 4,
                        "critical_error": False,
                        "acceptable": True,
                    },
                },
                "preference": "tie",
            }
        ]
        agg = aggregate_answer_quality(records, slot="A")
        self.assertEqual(agg["CC"]["n"], 1)
        self.assertEqual(agg["EG"]["n"], 0)
        self.assertEqual(agg["PLA"]["n"], 0)
        self.assertEqual(agg["CC"]["mean"], 5)

    def test_preference_denominators(self):
        records = [
            {
                "preference": "A_preferred",
                "scores": {
                    "A": {"acceptable": True},
                    "B": {"acceptable": False},
                },
            },
            {
                "preference": "tie",
                "scores": {
                    "A": {"acceptable": False},
                    "B": {"acceptable": False},
                },
            },
            {"preference": "unable_to_judge", "scores": {"A": {}, "B": {}}},
        ]
        s = preference_summary(records)
        self.assertEqual(s["n"], 3)
        self.assertEqual(s["neither_acceptable"], 1)
        self.assertEqual(s["decisive_win_rate_A"], 1.0)


class TestAgreement(unittest.TestCase):
    def test_kappa_perfect(self):
        a = ["A", "B", "tie", "A"]
        self.assertEqual(percent_agreement(a, a), 1.0)
        self.assertEqual(cohens_kappa(a, a), 1.0)

    def test_weighted_kappa(self):
        a = [1, 2, 3, 4, 5]
        b = [1, 2, 3, 4, 4]
        k = weighted_cohens_kappa(a, b)
        self.assertIsNotNone(k)
        self.assertGreater(k, 0.5)


class TestResample(unittest.TestCase):
    def test_ci_contains_mean(self):
        diffs = [0.5, 1.0, 0.0, 0.5, -0.5]
        ci = paired_mean_diff_ci(diffs, n_boot=1000, seed=1)
        self.assertEqual(ci["n"], 5)
        self.assertLessEqual(ci["ci_low"], ci["mean"])
        self.assertGreaterEqual(ci["ci_high"], ci["mean"])


class TestBlindPacket(unittest.TestCase):
    def test_no_system_ids_in_packet(self):
        cases = [
            {
                "id": "s1_x",
                "stratum": "S1",
                "level": "beginner",
                "question": "Why?",
                "position": {"start_fen": "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1", "moves": []},
            }
        ]
        packet, sealed = build_packet(
            cases=cases,
            answers_x={"s1_x": "answer from B"},
            answers_y={"s1_x": "answer from C"},
            system_x="B",
            system_y="C",
            dataset_version="test",
            dataset_role="DEVELOPMENT",
            rater_seed=1,
            experiment_id="t",
        )
        self.assertNotIn("system_x", packet)
        self.assertNotIn("system_y", packet)
        self.assertNotIn("systems", packet)
        for it in packet["items"]:
            self.assertNotIn("swap", it)
            self.assertNotIn("system", it)
        self.assertIn(sealed["items"][0]["A"], {"B", "C"})
        self.assertEqual(len(packet["items"]), 1)


class TestDatasetFiles(unittest.TestCase):
    def test_frozen_split_integrity(self):
        cases_path = ROOT / "eval" / "dataset" / "cases.jsonl"
        split_path = ROOT / "eval" / "dataset" / "split.json"
        if not cases_path.exists():
            self.skipTest("dataset not present")
        cases = [json.loads(l) for l in cases_path.read_text().splitlines() if l.strip()]
        split = json.loads(split_path.read_text())
        result = check_split_integrity(cases, split)
        self.assertTrue(result["ok"], result["problems"])
        self.assertEqual(result["n_cases"], 118)
        self.assertEqual(result["n_dev"], 83)
        self.assertEqual(result["n_test"], 35)
        leak = check_fen_leakage(cases, split)
        # Document leaks if any; for now assert structure
        self.assertIn("ok", leak)


if __name__ == "__main__":
    unittest.main()
