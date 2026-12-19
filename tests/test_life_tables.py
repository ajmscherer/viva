# Copyright (c) 2026 Alexandre Scherer
# See LICENSE and COMMERCIAL-LICENSE.md

import pytest

from viva import generateFlowEngine, get_available_tables, get_table, parse
from viva.life_tables import resolve_life_table


def _table(source: str) -> str:
    life = parse(source).lives[0]
    return resolve_life_table(
        life.typ, life.mortality_table, life.country, life.smoking
    )


def test_omitted_clause_stays_on_ssa_2023():
    assert _table("life: Pat, woman, born 1968") == "SSA_2023_female"
    assert _table("life: Pat, female, born 1968") == "SSA_2023_female"
    assert _table("person: Pat, man, born 1968") == "SSA_2023_male"
    assert _table("life: Pat, person, born 1968") == "SSA_2023_male"
    assert parse("life: Pat, woman, born 1968").lives[0].country is None
    assert parse("life: Pat, woman, born 1968").lives[0].smoking is None


def test_explicit_mortality_name_is_kept():
    life = parse(
        'life: "José María", "head of household", born 1960, mortality = [INSEE 2024]'
    ).lives[0]
    assert life.mortality_table == "INSEE 2024"
    assert life.country is None
    assert life.smoking is None
    assert resolve_life_table(life.typ, life.mortality_table, None, None) == "INSEE 2024"


def test_country_japan_uses_the_bundled_2025_period_table():
    assert _table("life: Aiko, woman, born 1968, country = Japan") == "JP_2025_female"
    assert _table('life: Aiko, man, born 1968, country = "Japan"') == "JP_2025_male"
    assert _table("life: Aiko, female, born 1968, country = JP") == "JP_2025_female"
    assert _table("person: Aiko, person, born 1968, country = Japan") == "JP_2025_both"
    life = parse("life: Aiko, woman, born 1968, country = Japan").lives[0]
    assert life.country == "Japan"
    assert life.mortality_table is None


def test_japan_table_is_the_jmd_2025_file_not_a_formula():
    female = get_table("JP_2025_female")
    male = get_table("JP_2025_male")
    both = get_table("JP_2025_both")
    assert female.metadata["year"] == 2025
    assert female.metadata["published_e0"] == pytest.approx(87.30)
    assert male.metadata["published_e0"] == pytest.approx(81.33)
    assert both.metadata["published_e0"] == pytest.approx(84.32)
    assert female.death_probability(0) == pytest.approx(0.00175)
    assert male.death_probability(0) == pytest.approx(0.00204)
    assert both.death_probability(0) == pytest.approx(0.00190)
    assert female.death_probability(110) == pytest.approx(1.0)
    assert female.death_probability(109) < 1.0
    assert "Japanese Mortality Database" in female.source
    assert "Not the MHLW" in female.source
    assert female.death_probability(0) != get_table("SSA_2023_female").death_probability(0)


def test_country_canada_uses_the_2024_period_table():
    assert _table("life: Pat, woman, born 1968, country = Canada") == "CA_2024_female"
    assert _table('life: Pat, man, born 1968, country = "Canada"') == "CA_2024_male"
    assert _table("life: Pat, female, born 1968, country = CA") == "CA_2024_female"
    assert _table("person: Pat, person, born 1968, country = Canada") == "CA_2024_both"


def test_canada_table_is_the_statcan_2024_file():
    female = get_table("CA_2024_female")
    male = get_table("CA_2024_male")
    both = get_table("CA_2024_both")
    assert female.metadata["year"] == 2024
    assert female.metadata["published_e0"] == pytest.approx(84.29)
    assert male.metadata["published_e0"] == pytest.approx(80.03)
    assert both.metadata["published_e0"] == pytest.approx(82.16)
    assert female.death_probability(0) == pytest.approx(0.00411)
    assert male.death_probability(0) == pytest.approx(0.00494)
    assert both.death_probability(0) == pytest.approx(0.00454)
    assert female.death_probability(110) == pytest.approx(1.0)
    assert female.death_probability(109) < 1.0
    assert "Statistics Canada" in female.source
    assert "Not a provincial table" in female.source
    assert female.death_probability(0) != get_table("SSA_2023_female").death_probability(0)


def test_united_states_uses_the_existing_ssa_tables():
    assert _table("life: Pat, woman, born 1968, country = US") == "SSA_2023_female"
    assert _table('life: Pat, man, born 1968, country = "United States"') == "SSA_2023_male"
    assert _table("life: Pat, person, born 1968, country = USA") == "SSA_2023_male"


def test_other_bundled_countries_use_their_period_tables():
    assert _table("life: Pat, woman, born 1968, country = France") == "FR_2025_female"
    assert _table("life: Pat, man, born 1968, country = FR") == "FR_2025_male"
    assert _table("person: Pat, person, born 1968, country = France") == "FR_2025_male"
    assert _table('life: Pat, woman, born 1968, country = "United Kingdom"') == "UK_2023-2025_female"
    assert _table("life: Pat, man, born 1968, country = UK") == "UK_2023-2025_male"
    assert _table("person: Pat, person, born 1968, country = Britain") == "UK_2023-2025_male"
    assert _table("life: Pat, woman, born 1968, country = Germany") == "DE_2023-2025_female"
    assert _table("life: Pat, man, born 1968, country = DE") == "DE_2023-2025_male"
    assert _table("life: Pat, woman, born 1968, country = Switzerland") == "CH_2025_female"
    assert _table("life: Pat, man, born 1968, country = CH") == "CH_2025_male"
    assert _table("life: Pat, woman, born 1968, country = Spain") == "ES_2025_female"
    assert _table("life: Pat, man, born 1968, country = ES") == "ES_2025_male"
    assert _table("person: Pat, person, born 1968, country = Spain") == "ES_2025_both"
    assert _table('life: Pat, woman, born 1968, country = "Hong Kong"') == "HK_2025_female"
    assert _table("life: Pat, man, born 1968, country = HK") == "HK_2025_male"
    assert _table("person: Pat, person, born 1968, country = HK") == "HK_2025_male"
    assert _table("life: Pat, woman, born 1968, country = Singapore") == "SG_2025_female"
    assert _table("life: Pat, man, born 1968, country = SG") == "SG_2025_male"
    assert _table("person: Pat, person, born 1968, country = Singapore") == "SG_2025_both"


def test_bundled_period_files_keep_the_office_qx():
    pins = {
        "FR_2025_female": (85.9, 0.0032, 100, 0.30036, "Insee"),
        "FR_2025_male": (80.3, 0.00405, 100, 0.36685, "Not a regional table"),
        "UK_2023-2025_female": (83.25, 0.003706, 100, 0.34499, "Not an England table"),
        "UK_2023-2025_male": (79.35, 0.004635, 100, 0.397635, "United Kingdom"),
        "DE_2023-2025_female": (83.43, 0.002971855, 100, 0.3688305119, "Not a Land table"),
        "DE_2023-2025_male": (78.82, 0.003379728, 100, 0.4183284123, "Destatis"),
        "CH_2025_female": (86.3, 0.003044, 99, 0.309139, "Not a canton table"),
        "CH_2025_male": (82.7, 0.00400187, 99, 0.37216246, "Bundesamt für Statistik"),
        "ES_2025_female": (86.53, 0.002395423, 99, 0.275040959, "Not a province table"),
        "ES_2025_male": (81.47, 0.002785846, 99, 0.287730436, "Instituto Nacional de Estadística"),
        "ES_2025_both": (84.05, 0.002596309, 99, 0.277892298, "national"),
        "HK_2025_female": (88.69, 0.00192733, 99, 0.20491133, "Not a China table"),
        "HK_2025_male": (83.13, 0.00137186, 99, 0.27263987, "Hong Kong"),
        "SG_2025_female": (86.0, 0.00231, 99, 0.28018, "resident population"),
        "SG_2025_male": (81.8, 0.00189, 99, 0.31512, "preliminary"),
        "SG_2025_both": (83.9, 0.00213, 99, 0.28387, "Singapore"),
    }
    ssa = get_table("SSA_2023_female").death_probability(0)
    for name, (e0, q0, last, q_last, source_bit) in pins.items():
        table = get_table(name)
        assert table.metadata["published_e0"] == pytest.approx(e0)
        assert table.metadata["last_age"] == last
        assert table.death_probability(0) == pytest.approx(q0)
        assert table.death_probability(last) == pytest.approx(q_last)
        assert table.death_probability(last) < 1.0
        assert last + 1 not in table.qx
        assert source_bit in table.source
        assert table.death_probability(0) != ssa
    assert "year" not in get_table("UK_2023-2025_female").metadata
    assert get_table("UK_2023-2025_female").metadata["period"] == "2023-2025"
    assert get_table("DE_2023-2025_male").metadata["period"] == "2023-2025"
    assert get_table("FR_2025_female").metadata["year"] == 2025
    assert "model estimate" in get_table("DE_2023-2025_male").source


def test_unbundled_and_unknown_countries_do_not_use_ssa():
    with pytest.raises(ValueError, match="does not bundle a period life table for Belgium"):
        parse("life: Pat, woman, born 1968, country = Belgium")
    with pytest.raises(ValueError, match="South Korea"):
        parse('life: Pat, man, born 1968, country = "South Korea"')
    with pytest.raises(ValueError, match="Italy"):
        parse("life: Pat, woman, born 1968, country = IT")
    with pytest.raises(ValueError, match="does not know a period life table"):
        parse("life: Pat, woman, born 1968, country = Atlantis")
    with pytest.raises(ValueError, match="does not know a period life table"):
        parse("life: Pat, woman, born 1968, country = England")
    with pytest.raises(ValueError, match="does not know a period life table"):
        parse('life: Pat, man, born 1968, country = "North Korea"')
    with pytest.raises(ValueError, match="US SSA"):
        parse("life: Pat, woman, born 1968, country = Chile")


def test_smoking_requires_an_official_cso_table_and_rejects_yes_no():
    with pytest.raises(ValueError, match="CSO_2017_ultimate_male_smoker"):
        parse("life: Pat, man, born 1968, smoking = smoker")
    with pytest.raises(ValueError, match="CSO_2017_ultimate_female_nonsmoker"):
        parse("life: Pat, woman, born 1968, smoking = nonsmoker")
    with pytest.raises(ValueError, match="illustrative 2017 CSO composite"):
        parse("life: Pat, male, born 1968, smoking = Smoker")
    for word in ("yes", "no", "true", "false"):
        with pytest.raises(ValueError, match="smoker or nonsmoker"):
            parse(f"life: Pat, man, born 1968, smoking = {word}")
    with pytest.raises(ValueError, match="man or a woman"):
        parse("life: Pat, person, born 1968, smoking = smoker")
    names = get_available_tables()
    assert "2017_CSO_male_composite" in names
    assert "CSO_2017_ultimate_male_smoker" not in names


def test_one_clause_only_and_japan_still_pays_yearly_amounts():
    with pytest.raises(Exception):
        parse("life: Pat, man, born 1968, country = Japan, smoking = smoker")
    with pytest.raises(Exception):
        parse(
            "life: Pat, woman, born 1968, mortality = SSA_2023_female, country = Japan"
        )
    source = """
    life: Aiko, woman, born 1968, country = Japan
    flow: pension, 1k per year, until Aiko's death
    """
    engine = generateFlowEngine(source, start_year=2026, horizon_years=20)
    first = engine.drawFlows(seed=1)
    second = engine.drawFlows(seed=1)
    assert first == second
    amounts = [row["amount"] for row in first if row["name"] == "pension"]
    assert amounts
    assert all(amount == 1000 for amount in amounts)


def test_two_clauses_on_the_resolver_are_rejected():
    with pytest.raises(ValueError, match="only one of mortality, country, or smoking"):
        resolve_life_table("woman", "SSA_2023_female", "Japan", None)
