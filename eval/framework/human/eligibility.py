"""Feedback eligibility for learning — prevent TEST leakage at access layer."""

from __future__ import annotations

LEARNING_BLOCKED_ROLES = frozenset({"FINAL_TEST", "HISTORICAL_TEST"})
LEARNING_ALLOWED_ROLES = frozenset(
    {"DEVELOPMENT", "HUMAN_FEEDBACK_LEARNING", "VALIDATION"}
)


def learning_eligible(dataset_role: str) -> bool:
    """Return whether feedback from this role may enter learning pipelines."""
    if dataset_role in LEARNING_BLOCKED_ROLES:
        return False
    if dataset_role in LEARNING_ALLOWED_ROLES:
        return True
    return False


def assert_learning_access(dataset_role: str) -> None:
    if not learning_eligible(dataset_role):
        raise PermissionError(
            f"Feedback from role {dataset_role!r} is not eligible for learning"
        )
