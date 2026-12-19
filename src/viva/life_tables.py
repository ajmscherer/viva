# Copyright (c) 2026 Alexandre Scherer
# See LICENSE and COMMERCIAL-LICENSE.md

"""Choose the one mortality table a life declaration uses."""

from __future__ import annotations

from .life import period_country, table_is_registered

# Display names for countries whose period table is a single age column.
# United States, Japan, Canada, France, the United Kingdom, Germany, Switzerland,
# Spain, Hong Kong, and Singapore are bundled. Belgium, Italy, Chile, South Korea,
# and Taiwan are named so a request fails clearly instead of silently using the US SSA table.
_LABELS = {
    "united states": "United States",
    "japan": "Japan",
    "france": "France",
    "united kingdom": "United Kingdom",
    "canada": "Canada",
    "germany": "Germany",
    "belgium": "Belgium",
    "italy": "Italy",
    "spain": "Spain",
    "switzerland": "Switzerland",
    "chile": "Chile",
    "south korea": "South Korea",
    "hong kong": "Hong Kong",
    "singapore": "Singapore",
    "taiwan": "Taiwan",
}

_ALIASES = {
    "united states": "united states",
    "us": "united states",
    "usa": "united states",
    "japan": "japan",
    "jp": "japan",
    "france": "france",
    "fr": "france",
    "united kingdom": "united kingdom",
    "uk": "united kingdom",
    "britain": "united kingdom",
    "canada": "canada",
    "ca": "canada",
    "germany": "germany",
    "de": "germany",
    "belgium": "belgium",
    "be": "belgium",
    "italy": "italy",
    "it": "italy",
    "spain": "spain",
    "es": "spain",
    "switzerland": "switzerland",
    "ch": "switzerland",
    "chile": "chile",
    "cl": "chile",
    "south korea": "south korea",
    "korea": "south korea",
    "kr": "south korea",
    "hong kong": "hong kong",
    "hk": "hong kong",
    "singapore": "singapore",
    "sg": "singapore",
    "taiwan": "taiwan",
    "tw": "taiwan",
}


def life_sex(typ: str) -> str:
    """woman and female use the female column. person stays person. Any other type is male."""
    gender = typ.strip().lower()
    if gender in ("woman", "female"):
        return "female"
    if gender == "person":
        return "person"
    return "male"


def resolve_life_table(
    typ: str,
    mortality_table: str | None = None,
    country: str | None = None,
    smoking: str | None = None,
) -> str:
    """Return the table id for one life.

    At most one of mortality, country, and smoking may be set.
    An omitted clause uses US SSA 2023 for that sex, as before.
    A missing country table or a missing official smoker table is an error.
    """
    chosen = [
        name
        for name, value in (
            ("mortality", mortality_table),
            ("country", country),
            ("smoking", smoking),
        )
        if value
    ]
    if len(chosen) > 1:
        listed = " and ".join(chosen)
        raise ValueError(
            "A life can use only one of mortality, country, or smoking. "
            f"This life sets {listed}."
        )
    if smoking:
        return _smoking_table(typ, smoking)
    if country:
        return _country_table(typ, country)
    if not mortality_table or mortality_table == "SSA_2023":
        if life_sex(typ) == "female":
            return "SSA_2023_female"
        return "SSA_2023_male"
    return mortality_table


def _smoking_table(typ: str, smoking: str) -> str:
    status = smoking.strip().lower()
    if status not in ("smoker", "nonsmoker"):
        raise ValueError(
            "smoking must be smoker or nonsmoker. "
            "yes, no, true, and false are not accepted. "
            "Omit smoking to keep the population table."
        )
    sex = life_sex(typ)
    if sex == "person":
        raise ValueError(
            f"smoking = {status} applies to a man or a woman. "
            "A person has no smoker column in the 2017 CSO ultimate tables."
        )
    table_sex = "female" if sex == "female" else "male"
    name = f"CSO_2017_ultimate_{table_sex}_{status}"
    if table_is_registered(name):
        return name
    raise ValueError(
        f"smoking = {status} needs the official 2017 CSO ultimate table {name}, "
        "which is not bundled. Viva will not substitute a population table "
        "or the illustrative 2017 CSO composite."
    )


def _country_table(typ: str, country: str) -> str:
    key = " ".join(country.strip().casefold().split())
    canonical = _ALIASES.get(key)
    if canonical is None:
        shown = country.strip()
        raise ValueError(
            f"Viva does not know a period life table for country {shown!r}. "
            "Use mortality = TableId to pin a table by name."
        )
    label = _LABELS.get(canonical, country.strip())
    spec = period_country(canonical)
    sex = life_sex(typ)
    name: str | None
    if spec is None:
        name = None
    elif sex == "female":
        name = spec.get("female")
    elif sex == "person":
        name = spec.get("both") or spec.get("male")
    else:
        name = spec.get("male")
    if name and table_is_registered(name):
        return name
    raise ValueError(
        f"Viva does not bundle a period life table for {label} in this version. "
        "country will not fall back to the US SSA table."
    )
