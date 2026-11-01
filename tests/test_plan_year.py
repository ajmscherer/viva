# Copyright (c) 2026 Alexandre Scherer
# See LICENSE and COMMERCIAL-LICENSE.md

import pytest
from lark.exceptions import UnexpectedInput

from viva import generateFlowEngine, parse


def _years(source: str, start: int = 2026, horizon: int = 100, **deaths: int) -> list[int]:
    engine = generateFlowEngine(source, start_year=start, horizon_years=horizon)
    flows = engine.getFlows(**deaths) if deaths else engine.drawFlows(seed=1)
    return [event["date"].year for event in flows]


def test_plan_year_is_always_relative_and_bare_year_keeps_the_old_rule():
    assert _years("flow: gift, 1k, in plan year 10") == [2035]
    assert _years("flow: gift, 1k, in year 10") == [2035]
    assert _years("flow: gift, 1k, in year 2035") == [2035]
    assert _years("flow: gift, 1k, in plan year 100") == [2125]
    assert _years("flow: phase, 1k per year, from year 100 to year 102") == []
    assert _years("flow: phase, 1k per year, from plan year 1 to plan year 3", horizon=10) == [2026, 2027, 2028]
    assert _years("flow: phase, 1k per year, from year 3 until plan year 5", horizon=10) == [2028, 2029, 2030]


def test_plan_year_inside_earliest_matches_a_bare_relative_year():
    source = """
    life: Alex, man, born 1980
    flow: Alex_premium, -2000 per year, until earliest of Alex's death and plan year 20
    flow: Alex_payout, 1000000, upon Alex's death, until plan year 20
    """
    names = {}
    engine = generateFlowEngine(source, start_year=2026, horizon_years=40)
    for event in engine.getFlows(Alex_death=2030):
        names.setdefault(event["name"], []).append(event["date"].year)
    assert names["Alex_premium"] == list(range(2026, 2031))
    assert names["Alex_payout"] == [2030]

    late = {}
    for event in engine.getFlows(Alex_death=2060):
        late.setdefault(event["name"], []).append(event["date"].year)
    assert late["Alex_premium"] == list(range(2026, 2046))
    assert "Alex_payout" not in late


def test_plan_year_event_fires_in_the_resolved_calendar_year():
    source = """
    event: retire, plan year 10, probability 100%
    flow: bonus, 5k, upon retire
    """
    assert _years(source, horizon=20) == [2035]


def test_plan_is_not_a_reserved_name():
    program = parse("life: plan, man, born 1980\nflow: plan, 1k per year")
    assert program.lives[0].name == "plan"
    assert program.flows[0].name == "plan"
    stored = parse("flow: phase, 1k per year, from plan year 3, for 2 years")
    assert stored.flows[0].modifiers[0] == {"kind": "from_year", "year": 3, "plan": True}


def test_plan_year_outside_1_to_100_is_rejected():
    for source in (
        "flow: gift, 1k, in plan year 0",
        "flow: gift, 1k, in plan year 101",
        "flow: gift, 1k, in plan year 2035",
    ):
        with pytest.raises(ValueError, match="plan year must be from 1 to 100"):
            parse(source)


def test_a_birth_year_cannot_be_a_plan_year():
    with pytest.raises(UnexpectedInput):
        parse("life: Alex, man, born plan year 1")
