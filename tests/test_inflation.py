# Copyright (c) 2026 Alexandre Scherer
# See LICENSE and COMMERCIAL-LICENSE.md

from datetime import date

import pytest

from viva import generateFlowEngine, parse


def _amounts(source: str, *, start_year: int = 2026, horizon_years: int = 5):
    engine = generateFlowEngine(source, start_year=start_year, horizon_years=horizon_years)
    return engine.getFlows({})


def test_unmarked_flow_stays_flat():
    rows = _amounts("flow: rent, -24k per year, for 3 years")
    assert [row["amount"] for row in rows] == [-24000.0, -24000.0, -24000.0]
    assert all("index" not in row for row in rows)


def test_rising_compounds_from_the_first_year():
    rows = _amounts("flow: rent, -24k per year, for 3 years, rising 2% per year")
    assert [round(row["amount"], 6) for row in rows] == [
        -24000.0,
        round(-24000.0 * 1.02, 6),
        round(-24000.0 * 1.02**2, 6),
    ]
    assert all("index" not in row for row in rows)
    assert rows[0]["date"] == date(2026, 1, 1)


def test_with_inflation_keeps_the_base_and_marks_the_series():
    rows = _amounts(
        "flow: pension, 40k per year, from plan year 2 to plan year 4, with inflation",
        horizon_years=6,
    )
    assert [row["amount"] for row in rows] == [40000.0, 40000.0, 40000.0]
    assert [row["index"] for row in rows] == ["inflation", "inflation", "inflation"]
    assert [row["series_start"] for row in rows] == [2027, 2027, 2027]
    assert [row["date"].year for row in rows] == [2027, 2028, 2029]


def test_one_time_rejects_growth_clauses():
    with pytest.raises(ValueError, match="one-time"):
        parse("flow: party, -100k, in year 2028, with inflation")
    with pytest.raises(ValueError, match="one-time"):
        parse("flow: party, -100k, in year 2028, rising 2% per year")


def test_both_clauses_are_rejected():
    with pytest.raises(ValueError, match="either"):
        parse("flow: rent, -24k per year, for 3 years, with inflation, rising 2% per year")


def test_total_cap_is_rejected_with_growth():
    with pytest.raises(ValueError, match="until N total"):
        parse("flow: gift, 10k per year, for 5 years, until 40k total, with inflation")
    with pytest.raises(ValueError, match="until N total"):
        parse("flow: gift, 10k per year, for 5 years, until 40k total, rising 2% per year")
