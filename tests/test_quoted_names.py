# Copyright (c) 2026 Alexandre Scherer
# See LICENSE and COMMERCIAL-LICENSE.md

import pytest
from lark.exceptions import UnexpectedInput

from viva import generateFlowEngine, parse


def test_delimited_names_parse_and_drop_the_delimiters():
    source = """
    life: "José María", man, born 1960
    event: [mariage de Léa], year 2030, probability 50%
    flow: pension, 24k per year, until "José María"'s death
    flow: estate, 1k, upon "José María".death
    flow: gift, 10k, upon [mariage de Léa]
    flow: late, 1k per year, starting at "José María"'s age 65
    """
    program = parse(source)
    assert program.lives[0].name == "José María"
    assert program.events[0].name == "mariage de Léa"
    assert '"' not in program.lives[0].name
    assert "[" not in program.events[0].name
    assert program.flows[0].modifiers[0] == {
        "kind": "until",
        "target": "José María",
        "attr": "death",
    }
    assert program.flows[1].modifiers[0] == {
        "kind": "upon",
        "target": "José María",
        "attr": "death",
    }
    assert program.flows[2].modifiers[0] == {"kind": "upon", "target": "mariage de Léa"}
    assert program.flows[3].modifiers[0] == {
        "kind": "starting_at_age",
        "target": "José María",
        "age": 65.0,
    }


def test_bare_quoted_and_bracketed_pat_are_one_life():
    source = """
    life: Pat, man, born 1960
    flow: a, 1k, upon Pat.death
    flow: b, 1k, upon "Pat".death
    flow: c, 1k, upon [Pat].death
    """
    program = parse(source)
    targets = [flow.modifiers[0]["target"] for flow in program.flows]
    assert targets == ["Pat", "Pat", "Pat"]
    assert program.lives[0].name == "Pat"


def test_either_delimiter_names_jose_maria():
    program = parse(
        'life: "José María", man, born 1960\n'
        'flow: pension, 1k per year, until [José María]\'s death'
    )
    assert program.lives[0].name == "José María"
    assert program.flows[0].modifiers[0]["target"] == "José María"


def test_mixed_alphabet_names_parse_in_either_delimiter():
    quoted = parse('life: "Léa 田中", woman, born 1980')
    bracket = parse("life: [Léa 田中], woman, born 1980")
    assert quoted.lives[0].name == bracket.lives[0].name == "Léa 田中"


def test_composed_and_decomposed_accents_are_one_name():
    composed = parse('life: "José", man, born 1960')
    decomposed = parse('life: "Jose\u0301", man, born 1960')
    bracket = parse("life: [Jose\u0301], man, born 1960")
    assert composed.lives[0].name == "José"
    assert decomposed.lives[0].name == composed.lives[0].name
    assert bracket.lives[0].name == composed.lives[0].name


def test_repeated_interior_spaces_stay_distinct():
    wide = parse('life: "Jean  Pierre", man, born 1960')
    narrow = parse('life: "Jean Pierre", man, born 1960')
    assert wide.lives[0].name == "Jean  Pierre"
    assert narrow.lives[0].name == "Jean Pierre"


def test_apostrophe_and_hyphen_stay_inside_the_name():
    assert parse('life: "Anne-Marie", woman, born 1970').lives[0].name == "Anne-Marie"
    assert parse("life: [O'Brien], man, born 1970").lives[0].name == "O'Brien"
    assert parse("life: [O’Brien], man, born 1970").lives[0].name == "O’Brien"


def test_delimited_names_work_in_every_name_position():
    source = """
    life: "José María", "head of household", born 1960, mortality = [INSEE 2024]
    event: [mariage], year 2030
    event: later, 2 years after [mariage]
    flow: allowance, 1k per year, from "José María"'s birth
    flow: first, 1k, upon earliest of "José María".death and [mariage]
    """
    program = parse(source)
    assert program.lives[0].typ == "head of household"
    assert program.lives[0].mortality_table == "INSEE 2024"
    assert program.events[1].time_window["event"] == "mariage"
    assert program.events[1].time_window["years"] == 2
    assert program.flows[0].modifiers[0] == {
        "kind": "from_birth",
        "target": "José María",
        "attr": "birth",
    }
    assert program.flows[1].modifiers[0] == {
        "kind": "upon",
        "op": "earliest",
        "members": [
            {"kind": "death", "target": "José María"},
            {"kind": "event", "name": "mariage"},
        ],
    }


def test_delimited_year_is_a_name_and_bare_year_stays_available():
    # A bare year in a name position already parses. Quotes and brackets
    # name the same life. The keyword year still introduces a calendar year.
    assert parse('life: "year", man, born 1960').lives[0].name == "year"
    assert parse("life: [year], man, born 1960").lives[0].name == "year"
    assert parse("life: year, man, born 1960").lives[0].name == "year"
    assert parse("flow: gift, 1k, in year 2030").flows[0].modifiers[0] == {
        "kind": "in_year",
        "year": 2030,
    }


@pytest.mark.parametrize(
    "source",
    [
        'life: "", man, born 1960',
        "life: [], man, born 1960",
        'life: "José ", man, born 1960',
        "life: [ José], man, born 1960",
        'life: "say "hi"", man, born 1960',
        'event: [say "hi"], year 2030',
        'life: "[Pat]", man, born 1960',
        'life: ["Pat"], man, born 1960',
        'life: "José\nMaría", man, born 1960',
        "event: [mariage\nde Léa], year 2030",
        'life: "Jean, Pierre", man, born 1960',
        'life: "José María", man, born 1960\n'
        'flow: pension, 1k per year, until "José María"s death',
        'life: "José María", man, born 1960\n'
        "flow: pension, 1k per year, until [José María]s death",
    ],
)
def test_illegal_delimited_names_are_rejected(source):
    with pytest.raises(UnexpectedInput):
        parse(source)


def test_existing_example_still_parses():
    source = open("examples/example_seminal.viva").read()
    program = parse(source)
    assert program.lives[0].name == "Paul"
    assert program.events[0].name == "child_birth"
    assert program.flows[0].name == "child_expense"


def test_bracket_upon_matches_the_quoted_event():
    source = """
    event: "mariage", year 2030, probability 100%
    flow: gift, 10k, upon [mariage]
    """
    program = parse(source)
    assert program.events[0].name == "mariage"
    assert program.flows[0].modifiers[0]["target"] == "mariage"
    engine = generateFlowEngine(source, start_year=2026, horizon_years=10)
    years = [item["date"].year for item in engine.drawFlows(seed=1)]
    assert years == [2030]
