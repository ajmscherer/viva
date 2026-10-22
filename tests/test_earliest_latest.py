# Copyright (c) 2026 Alexandre Scherer
# See LICENSE and COMMERCIAL-LICENSE.md

import pytest
from lark.exceptions import UnexpectedInput

from viva import generateFlowEngine, parse


def _years(source: str, start: int = 2026, horizon: int = 20, **realized) -> list[int]:
    engine = generateFlowEngine(source, start_year=start, horizon_years=horizon)
    events = engine.getFlows(**realized) if realized else engine.getFlows()
    return [event["date"].year for event in events]


def test_and_list_and_parenthetical_list_match():
    lives = """
    life: Paul, man, born 1980
    event: sale, year 2030
    event: ipo, year 2034
    """
    and_form = parse(
        lives + "flow: bonus, 10k, upon earliest of sale and ipo and Paul.death"
    )
    paren_forms = [
        "flow: bonus, 10k, upon earliest of (sale, ipo, and Paul.death)",
        "flow: bonus, 10k, upon earliest of (sale, ipo, Paul.death)",
        "flow: bonus, 10k, upon earliest of (sale, ipo and Paul.death)",
    ]
    expected = and_form.flows[0].modifiers
    for src in paren_forms:
        assert parse(lives + src).flows[0].modifiers == expected

    program = parse(
        """
        life: John, man, born 1970
        life: Lucy, woman, born 1972
        life: Marcia, woman, born 1975
        event: FirstToDie, latest of (John's death, Lucy's death, and Marcia's death)
        """
    )
    assert program.events[0].time_window["kind"] == "latest"
    assert program.events[0].time_window["members"] == [
        {"kind": "death", "target": "John"},
        {"kind": "death", "target": "Lucy"},
        {"kind": "death", "target": "Marcia"},
    ]


def test_comma_after_parentheses_starts_the_next_modifier():
    program = parse(
        """
        event: sale, year 2030
        event: ipo, year 2034
        flow: bonus, 10k per year, upon earliest of (sale, ipo), for 5 years
        """
    )
    kinds = [modifier["kind"] for modifier in program.flows[0].modifiers]
    assert kinds == ["upon", "for"]


def test_rejected_list_shapes():
    bad = [
        "event: sale, year 2030\nevent: ipo, year 2034\nflow: bonus, 10k, upon earliest of sale, ipo",
        "event: sale, year 2030\nflow: bonus, 10k, upon earliest of (sale)",
        "event: sale, year 2030\nevent: ipo, year 2034\nflow: bonus, 10k, upon earliest of sale and latest of ipo and sale",
        "event: sale, year 2030\nflow: bonus, 10k, upon earlier of sale and ipo",
    ]
    for src in bad:
        with pytest.raises(UnexpectedInput):
            parse(src)


def test_earliest_and_latest_pick_min_and_max():
    source = """
    event: sale, year 2030, probability 50%
    event: ipo, year 2034, probability 50%
    flow: early, 1k, upon earliest of sale and ipo
    flow: late, 1k, upon latest of sale and ipo
    """
    engine = generateFlowEngine(source, start_year=2026, horizon_years=20)

    both = engine.getFlows(sale=True, ipo=True)
    assert [e["date"].year for e in both if e["name"] == "early"] == [2030]
    assert [e["date"].year for e in both if e["name"] == "late"] == [2034]

    sale_only = engine.getFlows(sale=True, ipo=False)
    assert [e["date"].year for e in sale_only if e["name"] == "early"] == [2030]
    assert [e["date"].year for e in sale_only if e["name"] == "late"] == [2030]

    neither = engine.getFlows(sale=False, ipo=False)
    assert neither == []


def test_until_uses_the_year_or_runs_to_the_horizon():
    source = """
    event: sale, year 2030, probability 50%
    event: ipo, year 2034, probability 50%
    flow: salary, 10k per year, from year 2026, until earliest of sale and ipo
    """
    assert _years(source, sale=True, ipo=False) == list(range(2026, 2031))
    assert _years(source, sale=False, ipo=False, horizon=10) == list(range(2026, 2036))


def test_year_member_is_a_floor_or_a_cap():
    source = """
    event: retirement, year 2032, probability 50%
    flow: late, 1k, upon latest of retirement and year 2035
    flow: early, 1k, upon earliest of retirement and year 2035
    """
    engine = generateFlowEngine(source, start_year=2026, horizon_years=20)
    retired = engine.getFlows(retirement=True)
    assert [e["date"].year for e in retired if e["name"] == "late"] == [2035]
    assert [e["date"].year for e in retired if e["name"] == "early"] == [2032]
    skipped = engine.getFlows(retirement=False)
    assert [e["date"].year for e in skipped if e["name"] == "late"] == [2035]
    assert [e["date"].year for e in skipped if e["name"] == "early"] == [2035]


def test_relative_year_inside_the_list():
    source = """
    event: sale, year 2030
    flow: bonus, 1k, upon earliest of sale and year 3
    """
    assert _years(source, start=2026) == [2028]


def test_death_and_birth_members():
    source = """
    life: Paul, man, born 1980
    life: Ada, woman, born 1984
    event: sale, year 2030
    flow: early, 1k, upon earliest of sale and Paul.death
    flow: late, 1k, upon latest of (sale, Paul's death)
    flow: gift, 1k, upon earliest of Paul's birth and Ada's birth
    """
    engine = generateFlowEngine(source, start_year=1970, horizon_years=80)
    early_death = engine.getFlows(Paul_death=2028, Ada_death=2040)
    assert [e["date"].year for e in early_death if e["name"] == "early"] == [2028]
    assert [e["date"].year for e in early_death if e["name"] == "late"] == [2030]
    assert [e["date"].year for e in early_death if e["name"] == "gift"] == [1980]

    later_death = engine.getFlows(Paul_death=2040, Ada_death=2044)
    assert [e["date"].year for e in later_death if e["name"] == "early"] == [2030]
    assert [e["date"].year for e in later_death if e["name"] == "late"] == [2040]


def test_named_aggregate_can_refer_to_another():
    source = """
    event: begin, earliest of pension_start and disability
    event: pension_start, latest of retirement and year 2035
    event: retirement, year 2032
    event: disability, year 2033, probability 50%
    flow: pension, 1k per year, from begin, until year 2040
    """
    assert _years(source, disability=False) == list(range(2035, 2041))
    assert _years(source, disability=True) == list(range(2033, 2041))


def test_years_after_an_aggregate():
    source = """
    event: child_birth, year 2030
    event: adoption, year 2028, probability 50%
    event: school, 1 years after earliest of child_birth and adoption
    flow: fees, 1k per year, from school, for 2 years
    """
    assert _years(source, adoption=False) == [2031, 2032]
    assert _years(source, adoption=True) == [2029, 2030]


def test_from_earliest_until_latest_on_one_flow():
    source = """
    event: job, year 2028, probability 50%
    event: sale, year 2032, probability 50%
    event: retire, year 2036, probability 50%
    flow: salary, 10k per year, from earliest of job and year 2029, until latest of retire and sale
    """
    assert _years(source, job=True, sale=False, retire=True) == list(range(2028, 2037))
    assert _years(source, job=False, sale=True, retire=False) == list(range(2029, 2033))
    assert _years(source, job=False, sale=False, retire=False, horizon=8) == list(
        range(2029, 2034)
    )


def test_one_time_from_earliest_pays_once():
    source = """
    event: sale, year 2030
    event: ipo, year 2034
    flow: bonus, 5k, from earliest of sale and ipo
    """
    assert _years(source) == [2030]


def test_until_latest_and_death():
    source = """
    life: Paul, man, born 1980
    event: sale, year 2034, probability 50%
    flow: salary, 10k per year, from year 2026, until latest of (sale, Paul.death)
    flow: stop, 10k per year, from year 2026, until earliest of sale and Paul.death
    """
    engine = generateFlowEngine(source, start_year=2026, horizon_years=20)
    early = engine.getFlows(sale=True, Paul_death=2030)
    assert [e["date"].year for e in early if e["name"] == "stop"] == list(range(2026, 2031))
    assert [e["date"].year for e in early if e["name"] == "salary"] == list(range(2026, 2035))
    late = engine.getFlows(sale=False, Paul_death=2031)
    assert [e["date"].year for e in late if e["name"] == "stop"] == list(range(2026, 2032))
    assert [e["date"].year for e in late if e["name"] == "salary"] == list(range(2026, 2032))


def test_years_after_latest():
    source = """
    event: grant, year 2030, probability 50%
    event: vest, year 2034, probability 50%
    event: payout_year, 2 years after latest of grant and vest
    flow: bonus, 1k, upon payout_year
    """
    assert _years(source, grant=True, vest=True) == [2036]
    assert _years(source, grant=True, vest=False) == [2032]
    assert _years(source, grant=False, vest=False) == []


def test_parenthetical_latest_starts_a_flow():
    source = """
    event: retirement, year 2032
    flow: pension, 1k per year, from latest of (retirement, year 2035), until year 2038
    """
    assert _years(source) == [2035, 2036, 2037, 2038]


def test_validation_errors():
    with pytest.raises(ValueError, match="Undeclared event"):
        parse("flow: bonus, 1k, upon earliest of sale and ipo")
    with pytest.raises(ValueError, match="Undeclared life"):
        parse("flow: bonus, 1k, upon earliest of Paul.death and year 2030")
    with pytest.raises(ValueError, match="Circular"):
        parse(
            """
            event: left, earliest of right and year 2030
            event: right, latest of left and year 2031
            """
        )
    with pytest.raises(ValueError, match="cannot have its own probability"):
        parse(
            """
            event: sale, year 2030
            event: ipo, year 2034
            event: first, earliest of sale and ipo, probability 50%
            """
        )
