# Copyright (c) 2026 Alexandre Scherer
# See LICENSE and COMMERCIAL-LICENSE.md

import pytest

from viva import generateFlowEngine, parse


def _years(source: str, start: int = 2026, horizon: int = 50) -> list[int]:
    engine = generateFlowEngine(source, start_year=start, horizon_years=horizon)
    return [event["date"].year for event in engine.drawFlows(seed=1)]


def test_named_age_uses_that_life():
    source = """
    life: Thomas, man, born 1968
    life: Cecile, woman, born 1970
    flow: pension, 10k per year, starting at Cecile's age 65
    """
    years = _years(source)
    assert years[0] == 2035
    assert years[-1] == 2075


def test_bare_age_still_uses_the_first_life():
    source = """
    life: Thomas, man, born 1968
    life: Cecile, woman, born 1970
    flow: pension, 10k per year, starting at age 65
    """
    assert _years(source)[0] == 2033


def test_age_floors_a_later_start_and_yields_to_one():
    early = """
    life: Thomas, man, born 1968
    event: retire, year 2030
    flow: pension, 10k per year, upon retire, starting at Thomas's age 65
    """
    late = """
    life: Thomas, man, born 1968
    event: retire, year 2040
    flow: pension, 10k per year, upon retire, starting at Thomas's age 65
    """
    assert _years(early, horizon=20)[0] == 2033
    assert _years(late, horizon=20)[0] == 2040


def test_named_age_is_parsed_onto_that_life():
    program = parse("life: Cecile, woman, born 1970\nflow: pension, 10k per year, starting at Cecile's age 65")
    assert program.flows[0].modifiers == [{"kind": "starting_at_age", "target": "Cecile", "age": 65.0}]


def test_unknown_life_is_rejected():
    with pytest.raises(ValueError, match="Undeclared life referenced: 'Cecile'"):
        parse("life: Thomas, man, born 1968\nflow: pension, 10k per year, starting at Cecile's age 65")
