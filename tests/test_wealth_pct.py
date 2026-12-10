# Copyright (c) 2026 Alexandre Scherer
# See LICENSE and COMMERCIAL-LICENSE.md

from datetime import date

import pytest

from viva import generateFlowEngine, parse


def _rows(source: str, *, start_year: int = 2026, horizon_years: int = 5):
    engine = generateFlowEngine(source, start_year=start_year, horizon_years=horizon_years)
    return engine.getFlows({})


def test_repeating_wealth_flow_emits_a_fraction_each_year():
    rows = _rows("flow: retirement_spend, -4% of wealth per year, for 3 years")
    assert [row["rate"] for row in rows] == [-0.04, -0.04, -0.04]
    assert [row["basis"] for row in rows] == ["wealth", "wealth", "wealth"]
    assert all("amount" not in row for row in rows)
    assert rows[0]["date"] == date(2026, 1, 1)
    assert rows[0]["currency"] == "USD"
    assert rows[0]["name"] == "retirement_spend"


def test_annually_is_the_same_fraction():
    rows = _rows("flow: advisory, -1% of wealth annually, for 2 years")
    assert [row["rate"] for row in rows] == [-0.01, -0.01]


def test_monthly_rate_is_annualized():
    rows = _rows("flow: fee, -1% of wealth per month, for 2 years")
    assert [row["rate"] for row in rows] == [-0.12, -0.12]


def test_positive_rate_is_money_in():
    rows = _rows("flow: save, 4% of wealth per year, for 1 years")
    assert rows[0]["rate"] == 0.04


def test_one_time_wealth_flow_emits_one_row():
    rows = _rows("flow: bequest, -10% of wealth, in year 2028", horizon_years=6)
    assert len(rows) == 1
    assert rows[0]["date"] == date(2028, 1, 1)
    assert rows[0]["rate"] == -0.10
    assert rows[0]["basis"] == "wealth"
    assert "amount" not in rows[0]


def test_upon_death_uses_the_realized_year():
    engine = generateFlowEngine(
        "life: Alex, person, born 1960\nflow: bequest, -10% of wealth, upon Alex.death",
        start_year=2026,
        horizon_years=40,
    )
    rows = engine.getFlows({"Alex_death": 2030})
    assert len(rows) == 1
    assert rows[0]["date"] == date(2030, 1, 1)
    assert rows[0]["rate"] == -0.10


def test_plan_year_window():
    rows = _rows(
        "flow: spend, -4% of wealth per year, from plan year 2 to plan year 4",
        horizon_years=6,
    )
    assert [row["date"].year for row in rows] == [2027, 2028, 2029]
    assert [row["rate"] for row in rows] == [-0.04, -0.04, -0.04]


def test_wealth_flow_parses_rate_as_percent_points():
    program = parse("flow: spend, -4.5% of wealth per year, for 2 years")
    flow = program.flows[0]
    assert flow.basis == "wealth"
    assert flow.rate == -4.5
    assert flow.amount == 0.0
    assert flow.period == "year"


def test_dollar_flow_stays_absolute():
    program = parse("flow: rent, -24k per year, for 3 years")
    flow = program.flows[0]
    assert flow.basis == "absolute"
    assert flow.rate is None
    assert flow.amount == -24000.0


def test_inflation_is_rejected():
    with pytest.raises(ValueError, match="with inflation"):
        parse("flow: spend, -4% of wealth per year, for 3 years, with inflation")


def test_rising_is_rejected():
    with pytest.raises(ValueError, match="rising"):
        parse("flow: spend, -4% of wealth per year, for 3 years, rising 1% per year")


def test_total_cap_is_rejected():
    with pytest.raises(ValueError, match="until N total"):
        parse("flow: spend, -4% of wealth per year, for 5 years, until 40k total")
