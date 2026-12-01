"""Verify boundary dates, provenance, bounded execution and concurrent calls."""

from concurrent.futures import ThreadPoolExecutor

import pytest

from onyx.tools.tool_implementations.search.aftercare_agentic_state import (
    AgentToolBudget,
    date_interval,
    is_aftercare_date_call,
    user_date_context,
)


def test_shared_action_date_signature_for_replay() -> None:
    assert is_aftercare_date_call(
        {"start_date": "2026-11-01", "end_date": "2026-12-01"}
    )
    assert not is_aftercare_date_call({"queries": ["日本退款"]})
    assert not is_aftercare_date_call(
        {"start_date": "2026-11-01", "end_date": "2026-12-01", "queries": []}
    )


@pytest.mark.parametrize("end,days", [("2026-12-01", 30), ("2026-12-02", 31)])
def test_window_boundary(end: str, days: int) -> None:
    result = date_interval("2026-11-01", end, [f"2026-11-01签收，{end}申请"])
    assert result["elapsed_days"] == days
    assert "不决定" in str(result["limitation"])


def test_leap_year_and_chinese_date_provenance() -> None:
    assert (
        date_interval("2024-02-28", "2024-03-01", ["2024年2月28日签收，2024/3/1申请"])[
            "elapsed_days"
        ]
        == 2
    )


@pytest.mark.parametrize(
    "start,end,sources",
    [
        ("2026-02-30", "2026-03-01", ["2026-02-30与2026-03-01"]),
        ("2026-12-02", "2026-12-01", ["2026-12-02与2026-12-01"]),
        ("2026-11-01", "2026-12-01", ["11-01签收，12-01申请"]),
        ("2026-11-01", "2026-12-01", ["2026-11-01签收"]),
        ("2026-11-01", "2026-12-01", []),
        ("2026-1-1", "2026-12-01", ["2026-01-01与2026-12-01"]),
    ],
)
def test_invalid_inferred_or_reversed_dates_fail(
    start: str, end: str, sources: list[str]
) -> None:
    with pytest.raises(ValueError):
        date_interval(start, end, sources)


def test_search_and_combined_budget() -> None:
    budget = AgentToolBudget()
    for index in range(3):
        budget.claim("internal_search", {"queries": [str(index)]})
    with pytest.raises(ValueError, match="预算"):
        budget.claim("internal_search", {"queries": ["fourth"]})
    budget.claim("aftercare_date_interval", {"start": "a"})
    with pytest.raises(ValueError, match="预算"):
        budget.claim("aftercare_date_interval", {"start": "b"})


def test_duplicate_and_per_turn_isolation() -> None:
    first, second = AgentToolBudget(), AgentToolBudget()
    first.claim("internal_search", {"queries": ["JP"]})
    with pytest.raises(ValueError, match="相同"):
        first.claim("internal_search", {"queries": ["JP"]})
    second.claim("internal_search", {"queries": ["JP"]})


def test_concurrent_calls_cannot_exceed_search_limit() -> None:
    budget = AgentToolBudget()

    def claim(index: int) -> bool:
        try:
            budget.claim("internal_search", {"queries": [str(index)]})
            return True
        except ValueError:
            return False

    with ThreadPoolExecutor(max_workers=8) as pool:
        assert sum(pool.map(claim, range(20))) == 3


def test_shared_year_calendar_normalization_and_event_roles() -> None:
    rows = user_date_context("2026-09-30付款，10-03签收，10-23申请")
    assert [row["date"] for row in rows] == ["2026-09-30", "2026-10-03", "2026-10-23"]
    assert [row["event"] for row in rows] == ["付款", "签收", "申请"]
    assert rows[1]["basis"] == "stated_year_context"


@pytest.mark.parametrize(
    "text",
    ["10-03签收，10-23申请", "2026-12-30付款，01-02签收", "2026-02-30付款，03-02签收"],
)
def test_missing_ambiguous_or_invalid_year_is_not_invented(text: str) -> None:
    assert not user_date_context(text)[-1]["date"]


def test_explicit_cross_year_and_leap_dates() -> None:
    assert (
        user_date_context("2026-12-30付款，2027-01-02签收")[-1]["date"] == "2027-01-02"
    )
    rows = user_date_context("2024年2月28日签收，3月1日申请")
    assert [row["date"] for row in rows] == ["2024-02-28", "2024-03-01"]


def test_event_prefix_not_rebound_to_previous_date() -> None:
    rows = user_date_context(
        "付款日为2026-01-05，签收日期2026-01-10，2026-11-20出现非人为故障"
    )
    assert [row["event"] for row in rows] == ["付款", "签收", "故障"]
