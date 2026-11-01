# Copyright (c) 2026 Alexandre Scherer
# See LICENSE and COMMERCIAL-LICENSE.md

import pytest

from viva import generateFlowEngine, parse


def _by_name(source: str, death: int, start: int = 2026, horizon: int = 40) -> dict[str, list[int]]:
    engine = generateFlowEngine(source, start_year=start, horizon_years=horizon)
    years: dict[str, list[int]] = {}
    for event in engine.getFlows(Alex_death=death):
        years.setdefault(event["name"], []).append(event["date"].year)
    return years


TERM = """
life: Alex, man, born 1980
flow: Alex_premium, -2000 per year, until earliest of Alex's death and year 20
flow: Alex_payout, 1000000, upon Alex's death, until year 20
"""


def test_term_payout_pays_only_through_the_term_year():
    early = _by_name(TERM, 2030)
    assert early["Alex_premium"] == list(range(2026, 2031))
    assert early["Alex_payout"] == [2030]

    on_term = _by_name(TERM, 2045)
    assert on_term["Alex_premium"] == list(range(2026, 2046))
    assert on_term["Alex_payout"] == [2045]

    late = _by_name(TERM, 2060)
    assert late["Alex_premium"] == list(range(2026, 2046))
    assert "Alex_payout" not in late

    engine = generateFlowEngine(TERM, start_year=2026, horizon_years=40)
    paid = [event for event in engine.getFlows(Alex_death=2030) if event["name"] == "Alex_payout"]
    assert paid[0]["amount"] == 1_000_000.0


def test_survivor_stream_still_runs_from_one_death_until_the_other():
    source = """
    life: Linda, woman, born 1960
    life: Alex, man, born 1962
    flow: survivor, 1000 per year, upon Linda's death, until Alex's death
    """
    engine = generateFlowEngine(source, start_year=2026, horizon_years=40)

    def years(linda: int, alex: int) -> list[int]:
        return [
            event["date"].year
            for event in engine.getFlows(Linda_death=linda, Alex_death=alex)
            if event["name"] == "survivor"
        ]

    assert years(2040, 2050) == list(range(2040, 2051))
    assert years(2040, 2032) == []


def test_one_time_duration_without_upon_stays_illegal():
    for src in (
        "flow: payout, 1m, for 20 years",
        "flow: payout, 1m, until year 20",
        "life: Alex, man, born 1980\nflow: payout, 1m, upon Alex's death, for 20 years",
    ):
        with pytest.raises(ValueError, match="per year|per month"):
            parse(src)
