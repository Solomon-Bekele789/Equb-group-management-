"""Performance budget validation tests (D08 §2.14)."""

import json
from pathlib import Path

import pytest


@pytest.mark.performance
def test_query_budgets_contract_is_valid() -> None:
    budget_file = Path(__file__).with_name("query_budgets.json")
    data = json.loads(budget_file.read_text(encoding="utf-8"))
    assert data["thresholds_ms"]["read_p95"] <= 300
    assert data["thresholds_ms"]["write_p95"] <= 500
    assert data["max_sql_queries"]["GET /api/v1/groups/{id}/dashboard"] <= 20
