# Copyright (c) 2026 Alexandre Scherer
# See LICENSE and COMMERCIAL-LICENSE.md

from viva import generateFlowEngine, parse


def test_person_and_life_declare_the_same_kind():
    source = """
    life: Pat, man, born 1960
    person: Sam, person, born 1970
    flow: pension, 1000 per year, from year 2035, for life
    """
    program = parse(source)
    assert [(life.name, life.typ, life.birth_year) for life in program.lives] == [
        ("Pat", "man", 1960),
        ("Sam", "person", 1970),
    ]
    assert program.flows[0].modifiers[-1] == {"kind": "for", "life": True}

    engine = generateFlowEngine(source, start_year=2026, horizon_years=20)
    assert [event["date"].year for event in engine.getFlows(Pat_death=2036)] == [2035, 2036]
