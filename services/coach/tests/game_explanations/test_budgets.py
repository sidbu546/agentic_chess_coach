from coach.game_explanations.budgets import ExplanationBudgets


def test_budgets_are_shared_not_reset_per_moment():
    b = ExplanationBudgets(max_tool_calls=5, max_engine_searches=3, max_llm_calls=2)
    assert b.allow_llm()
    b.record_llm()
    assert b.llm_calls == 1
    # Simulate tools across multiple historical roots / moments on the same budget object.
    for _ in range(3):
        assert b.allow_tool("review_move")
        b.record_tool("review_move")
    assert b.engine_searches == 3
    assert not b.allow_tool("analyze_position")  # engine budget exhausted
    assert "engine_search_budget_exhausted" in b.notes
    # Non-engine tools still count toward tool budget.
    assert b.allow_tool("list_investigation_positions")
    b.record_tool("list_investigation_positions")
    b.record_tool("inspect_relationships")
    assert b.tool_calls == 5
    assert not b.allow_tool("consult_knowledge")


def test_cost_unknown_not_zero_policy():
    # Documented contract: diagnostics should use None for unknown cost, not 0.0.
    snap = ExplanationBudgets().snapshot()
    assert "cost_usd" not in snap["used"]
