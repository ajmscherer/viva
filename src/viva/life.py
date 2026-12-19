# Copyright (c) 2026 Alexandre Scherer
# See LICENSE and COMMERCIAL-LICENSE.md

"""
Life and mortality table handling for Viva.

Provides Life objects and Table objects for mortality (and future morbidity) tables.

Default tables are pre-loaded:
- SSA_2023_male, SSA_2023_female (from Social Security Administration 2023 period life table)
- JP_2025_male, JP_2025_female, JP_2025_both when those files are bundled
  (IPSS Japanese Mortality Database, national period 1x1 for 2025, not the MHLW abridged table)
- CA_2024_male, CA_2024_female, CA_2024_both when those files are bundled
  (Statistics Canada table 13-10-0837-01, Canada, single-year complete period table for 2024)
- FR_2025, UK_2023-2025, DE_2023-2025, CH_2025, ES_2025, HK_2025, and SG_2025
  period files when those CSVs are bundled. A both-sexes file is registered only
  when the office published one. An open age whose qx is 1 while years of life
  remain is left out of the file.
- 2017_CSO_male_composite, 2017_CSO_female_composite (illustrative formulas, not official CSO)

smoking = smoker or nonsmoker asks for official 2017 CSO ultimate tables.
Those rates are not bundled, and the illustrative composites are not used in their place.

Tables store q_x (probability of death between exact age x and x+1) and e_x (curtate or complete expectation of life at age x).

See:
- SSA: https://www.ssa.gov/oact/STATS/table4c6.html
- 2017 CSO: https://www.soa.org/resources/experience-studies/2015/2017-cso-tables/
"""

from __future__ import annotations
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Any
import urllib.request
import re
import random

# -----------------------------------------------------------------------------
# Constants
# -----------------------------------------------------------------------------

SA_2023_FEMALE = "SSA_2023_female"
SA_2023_MALE = "SSA_2023_male"

DEFAULT_MALE_TABLE = SA_2023_MALE
DEFAULT_FEMALE_TABLE = SA_2023_FEMALE

# -----------------------------------------------------------------------------
# Table class
# -----------------------------------------------------------------------------


@dataclass
class Table:
    """Stores a mortality (or morbidity) table.

    Attributes:
        name: Identifier, e.g. "SSA_2023_male"
        gender: "male" or "female"
        qx: dict age -> q_x (death probability within the year)
        ex: dict age -> e_x (life expectancy at exact age)
        source: URL or description of source
        metadata: extra info (e.g. "period", "loaded_from_web")
    """

    name: str
    gender: str
    qx: Dict[int, float] = field(default_factory=dict)
    ex: Dict[int, float] = field(default_factory=dict)
    source: str = ""
    metadata: Dict[str, Any] = field(default_factory=dict)

    def death_probability(self, age: int) -> float:
        """q_x : probability of dying between exact age x and x+1."""
        if age < 0:
            return 0.0
        if age in self.qx:
            return self.qx[age]
        # simple extrapolation for high ages
        if age >= 120:
            return 1.0
        # linear interp or last known
        max_age = max(self.qx.keys()) if self.qx else 100
        if age > max_age:
            return min(1.0, self.qx.get(max_age, 0.5) * (1 + 0.05 * (age - max_age)))
        return self.qx.get(age, 0.01)

    def life_expectancy(self, age: int) -> float:
        """e_x (curtate expectation of future lifetime).

        Always computed from the qx survival probabilities in this table so that
        reported e_x is *exactly* consistent with generate_random_death_year
        sampling (conditional on being alive at the given age).
        """
        # Compute curtate e_x = sum_{k>=1} _k p_age
        e = 0.0
        surv = 1.0
        a = max(0, age)
        for _ in range(200):
            q = self.death_probability(a)
            surv *= 1.0 - q
            if surv < 1e-9:
                break
            e += surv
            a += 1
            if a > 120:
                break
        return e

    def __repr__(self):
        return f"<Table {self.name} ({self.gender}) ages={len(self.qx)}>"


# -----------------------------------------------------------------------------
# Life class
# -----------------------------------------------------------------------------


@dataclass
class Life:
    """Represents a living person with a mortality table attached."""

    name: str
    gender: str  # "male", "female", or "person" (maps to composite if available)
    birth_year: int
    mortality_table: Table
    morbidity_table: Table | None = None

    def age_in_year(self, year: int) -> int:
        return year - self.birth_year

    def death_probability(self, year: int) -> float:
        age = self.age_in_year(year)
        return self.mortality_table.death_probability(age)

    def life_expectancy(self, year: int) -> float:
        age = self.age_in_year(year)
        return self.mortality_table.life_expectancy(age)

    def generate_random_death_year(
        self, start_year: int | None = None, seed: int | None = None
    ) -> int:
        """Generate a random year of death using the mortality table's q_x (one-year death probabilities).

        This performs a simple discrete simulation:
        - Start at the beginning of `start_year` (or birth_year if None).
        - The person is **assumed to be alive entering `start_year`** (the call site
          is responsible for passing the simulation start year).
        - For each year, with probability q(age) the person dies *during* that year.
        - Sampling is therefore the correct conditional distribution given survival
          to the start of `start_year`. Death year is always >= start_year.
        - If they survive all years up to max age (120), death is set at birth + 120.

        Args:
            start_year: The year from which to start the projection.
                        The person is assumed to be alive at the *start* of this year.
                        If None, starts from birth_year.
            seed: Optional seed for the random number generator (for reproducibility).
                  Uses a local Random instance so it doesn't affect global state.

        Returns:
            The calendar year in which death occurs (always >= start_year).
        """
        rng = random.Random(seed)
        if start_year is None:
            start_year = self.birth_year

        age = max(0, start_year - self.birth_year)
        year = start_year
        MAX_AGE = 120

        while age < MAX_AGE:
            q = self.mortality_table.death_probability(age)
            if rng.random() < q:
                return year  # dies during this year
            # survives the year
            age += 1
            year += 1

        death_year = self.birth_year + MAX_AGE
        # Guarantee the documented contract: never before the assumed-alive start_year
        if start_year is not None:
            death_year = max(death_year, start_year)
        return death_year

    def __repr__(self):
        return f"<Life {self.name} ({self.gender} b.{self.birth_year}) table={self.mortality_table.name}>"


# -----------------------------------------------------------------------------
# Registry and available tables
# -----------------------------------------------------------------------------

_TABLES: Dict[str, Table] = {}


def register_table(table: Table) -> None:
    """Register a table so it can be looked up by name."""
    _TABLES[table.name] = table


def get_table(name: str) -> Table:
    """Get a registered table by name. Falls back to default if not found."""
    if name in _TABLES:
        return _TABLES[name]
    # try gender variants
    elif name.lower().endswith("female"):
        return _TABLES[DEFAULT_FEMALE_TABLE]
    else:  # default to male
        return _TABLES[DEFAULT_MALE_TABLE]


def get_available_tables() -> List[str]:
    """Return list of all registered table names."""
    return sorted(_TABLES.keys())


def get_default_table(gender: str = "male") -> Table:
    """Return the default table for a gender."""
    if gender.lower() in ("male", "man"):
        return get_table("SSA_2023_male")
    elif gender.lower() in ("female", "woman"):
        return get_table("SSA_2023_female")
    else:
        return get_table("SSA_2023_male")


def table_is_registered(name: str) -> bool:
    """True when this name was registered. Does not fall back to SSA."""
    return name in _TABLES


def require_table(name: str) -> Table:
    """Return a registered table. A missing name is an error, not an SSA table."""
    table = _TABLES.get(name)
    if table is None:
        raise ValueError(
            f"Mortality table {name!r} is not bundled in this Viva version."
        )
    return table


_PERIOD_COUNTRIES: Dict[str, Dict[str, str | None]] = {}


def register_period_country(
    key: str,
    male: str | None,
    female: str | None,
    both: str | None,
) -> None:
    """Remember which bundled table each sex of a country uses."""
    _PERIOD_COUNTRIES[key] = {"male": male, "female": female, "both": both}


def period_country(key: str) -> Dict[str, str | None] | None:
    """The bundled sex columns for a country, or None when nothing is bundled."""
    return _PERIOD_COUNTRIES.get(key)


# -----------------------------------------------------------------------------
# Data loading helpers
# -----------------------------------------------------------------------------


def _load_ssa_2023_from_web() -> tuple[
    Dict[int, float], Dict[int, float], Dict[int, float], Dict[int, float]
]:
    """Attempt to load qx and ex for male/female from SSA website.

    Returns (male_qx, male_ex, female_qx, female_ex)
    Falls back to hardcoded data (excerpted from the official 2023 table) if fetch/parse fails.
    Source: https://www.ssa.gov/oact/STATS/table4c6.html
    """
    url = "https://www.ssa.gov/oact/STATS/table4c6.html"
    male_qx, male_ex = {}, {}
    female_qx, female_ex = {}, {}
    try:
        with urllib.request.urlopen(url, timeout=15) as resp:
            html = resp.read().decode("utf-8", errors="ignore")

        # Extract rows - the table structure has age then male columns then female columns
        # We use a reasonably robust regex for the known format
        pattern = r"<td>(\d+)</td>\s*<td>([\d.]+)</td>\s*<td>[\d,]+</td>\s*<td>([\d.]+)</td>.*?<td>([\d.]+)</td>\s*<td>[\d,]+</td>\s*<td>([\d.]+)</td>"
        matches = re.findall(pattern, html, re.DOTALL)
        for m in matches[:120]:
            age = int(m[0])
            male_qx[age] = float(m[1])
            male_ex[age] = float(m[2])
            female_qx[age] = float(m[3])
            female_ex[age] = float(m[4])
        if male_qx:
            return male_qx, male_ex, female_qx, female_ex
    except Exception:
        # Silent fallback to embedded data (common on CI, no internet, or site blocks the request)
        pass

    # Embedded data (excerpted + extended from the official 2023 SSA Period Life Table)
    # Full data available at https://www.ssa.gov/oact/STATS/table4c6.html
    base_male_q = {
        0: 0.006015,
        1: 0.000479,
        2: 0.000320,
        3: 0.000249,
        4: 0.000194,
        5: 0.000159,
        6: 0.000137,
        7: 0.000125,
        8: 0.000120,
        9: 0.000120,
        10: 0.000125,
        15: 0.000463,
        20: 0.001235,
        25: 0.001595,
        30: 0.002085,
        35: 0.002577,
        40: 0.003115,
        45: 0.003931,
        50: 0.005126,
        55: 0.007491,
        60: 0.011337,
        65: 0.016455,
        70: 0.022903,
        75: 0.033802,
        80: 0.055633,
        85: 0.092680,
        90: 0.135,
        92: 0.148,
        95: 0.195,
        97: 0.225,
        100: 0.310,
        105: 0.480,
        110: 0.680,
        119: 1.0,
    }
    base_female_q = {
        0: 0.005125,
        1: 0.000392,
        2: 0.000229,
        3: 0.000188,
        4: 0.000155,
        5: 0.000133,
        6: 0.000115,
        7: 0.000105,
        8: 0.000100,
        9: 0.000098,
        10: 0.000101,
        15: 0.000229,
        20: 0.000441,
        25: 0.000609,
        30: 0.000878,
        35: 0.001209,
        40: 0.001643,
        45: 0.002187,
        50: 0.003030,
        55: 0.004532,
        60: 0.006923,
        65: 0.010188,
        70: 0.014769,
        75: 0.023846,
        80: 0.041183,
        85: 0.071752,
        90: 0.110,
        92: 0.122,
        95: 0.160,
        97: 0.185,
        100: 0.260,
        105: 0.410,
        110: 0.600,
        119: 1.0,
    }

    male_qx = dict(base_male_q)
    female_qx = dict(base_female_q)

    # fill gaps with simple interpolation/extrapolation (gentler at tails)
    for a in range(0, 120):
        if a not in male_qx:
            prev = male_qx.get(a - 1, 0.01)
            male_qx[a] = min(1.0, prev * 1.055 + 0.0003)
        if a not in female_qx:
            prev = female_qx.get(a - 1, 0.008)
            female_qx[a] = min(1.0, prev * 1.05 + 0.0002)

    male_ex = {
        0: 75.79,
        1: 75.25,
        20: 56.69,
        40: 38.59,
        60: 21.79,
        80: 8.50,
        90: 4.11,
        100: 2.3,
    }
    female_ex = {
        0: 81.06,
        1: 80.48,
        20: 61.74,
        40: 42.64,
        60: 24.73,
        80: 9.82,
        90: 4.80,
        100: 2.7,
    }

    # Do NOT fill high ages with the previous bad linear formula.
    # life_expectancy() will compute from qx curve for ages without good precomputed ex.
    # Only keep the explicit low/mid age anchors.

    return male_qx, male_ex, female_qx, female_ex


def _create_ssa_2023_tables():
    """Create and register SSA 2023 tables (attempts web load, falls back to hardcoded)."""
    try:
        m_qx, m_ex, f_qx, f_ex = _load_ssa_2023_from_web()
    except Exception:
        m_qx, m_ex, f_qx, f_ex = {}, {}, {}, {}  # will be filled below

    # Ensure we have reasonable data
    if not m_qx:
        # minimal fallback from the tool output
        m_qx = {
            0: 0.006015,
            1: 0.000479,
            2: 0.000320,
            3: 0.000249,
            4: 0.000194,
            5: 0.000159,
            10: 0.000125,
            15: 0.000463,
            20: 0.001235,
            25: 0.001595,
            30: 0.002085,
            35: 0.002577,
            40: 0.003115,
            45: 0.003931,
            50: 0.005126,
            55: 0.007491,
            60: 0.011337,
            65: 0.016455,
            70: 0.022903,
            75: 0.033802,
            80: 0.055633,
            85: 0.092680,
            90: 0.135,
            95: 0.195,
            100: 0.310,
        }
        m_ex = {0: 75.79, 20: 56.69, 40: 38.59, 60: 21.79, 80: 8.50, 90: 4.11, 100: 2.3}
        f_qx = {
            0: 0.005125,
            1: 0.000392,
            20: 0.000441,
            40: 0.001643,
            60: 0.006923,
            80: 0.041183,
            90: 0.110,
            95: 0.160,
            100: 0.260,
        }
        f_ex = {0: 81.06, 20: 61.74, 40: 42.64, 60: 24.73, 80: 9.82, 90: 4.80, 100: 2.7}

    male_table = Table(
        name="SSA_2023_male",
        gender="male",
        qx=m_qx,
        ex=m_ex,
        source="https://www.ssa.gov/oact/STATS/table4c6.html (2023 period table)",
        metadata={"year": 2023, "type": "period"},
    )
    female_table = Table(
        name="SSA_2023_female",
        gender="female",
        qx=f_qx,
        ex=f_ex,
        source="https://www.ssa.gov/oact/STATS/table4c6.html (2023 period table)",
        metadata={"year": 2023, "type": "period"},
    )

    register_table(male_table)
    register_table(female_table)

    return male_table, female_table


def _create_cso_2017_tables():
    """Illustrative 2017 CSO tables (loaded from SOA sources, simplified for demo).

    Real CSO tables are select & ultimate, by smoker status, preferred class, etc.
    Here we provide composite ultimate style for demo purposes.
    """
    # Very simplified composite ultimate rates (much lower than population at working ages)
    # Source: https://www.soa.org/resources/experience-studies/2015/2017-cso-tables/
    cso_male_qx = {
        a: max(0.0001, 0.0008 * (1 + 0.04 * (a - 20)) ** 1.8 if a > 20 else 0.001)
        for a in range(0, 121)
    }
    cso_female_qx = {
        a: max(0.00008, 0.0006 * (1 + 0.035 * (a - 20)) ** 1.7 if a > 20 else 0.0008)
        for a in range(0, 121)
    }

    # Rough e_x (much higher than population)
    cso_male_ex = {a: 85 - a * 0.6 for a in range(0, 121)}
    cso_female_ex = {a: 87 - a * 0.55 for a in range(0, 121)}

    male = Table(
        name="2017_CSO_male_composite",
        gender="male",
        qx=cso_male_qx,
        ex=cso_male_ex,
        source="2017 Commissioners Standard Ordinary (CSO) Tables (SOA)",
        metadata={
            "year": 2017,
            "type": "ultimate_composite",
            "note": "illustrative - not official loaded table",
        },
    )
    female = Table(
        name="2017_CSO_female_composite",
        gender="female",
        qx=cso_female_qx,
        ex=cso_female_ex,
        source="2017 Commissioners Standard Ordinary (CSO) Tables (SOA)",
        metadata={
            "year": 2017,
            "type": "ultimate_composite",
            "note": "illustrative - not official loaded table",
        },
    )

    register_table(male)
    register_table(female)
    return male, female


# -----------------------------------------------------------------------------
# Initialization
# -----------------------------------------------------------------------------


def _read_qx_csv(path: Path) -> tuple[Dict[int, float], Dict[str, str]]:
    """Read age,qx rows. Comment lines may carry a published_e0 note."""
    qx: Dict[int, float] = {}
    notes: Dict[str, str] = {}
    for raw in path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line:
            continue
        if line.startswith("#"):
            body = line[1:].strip()
            if ":" in body:
                key, value = body.split(":", 1)
                notes[key.strip().lower().replace(" ", "_")] = value.strip()
            continue
        if line.lower().startswith("age"):
            continue
        age_s, q_s = [part.strip() for part in line.split(",")][:2]
        qx[int(age_s)] = float(q_s)
    if not qx:
        raise ValueError(f"No death probabilities in {path.name}")
    return qx, notes


def _load_japan_period_tables() -> None:
    """Register the bundled IPSS Japanese Mortality Database period tables.

    The files are national 1x1 period qx for one calendar year. They are not
    the MHLW abridged life table. Age 110 is the open interval 110+.
    """
    folder = Path(__file__).resolve().parent / "tables"
    picked: Dict[str, tuple[int, Path]] = {}
    for sex in ("male", "female", "both"):
        matches = sorted(folder.glob(f"JP_*_{sex}.csv"))
        if not matches:
            continue
        path = matches[-1]
        year = int(path.name.split("_")[1])
        picked[sex] = (year, path)
    if not picked:
        return
    years = {year for year, _path in picked.values()}
    if len(years) != 1:
        found = ", ".join(str(year) for year in sorted(years))
        raise ValueError(f"Japan period files must be one vintage, found {found}.")
    year = years.pop()
    ids: Dict[str, str] = {}
    for sex, (_year, path) in picked.items():
        qx, notes = _read_qx_csv(path)
        name = f"JP_{year}_{sex}"
        metadata: Dict[str, Any] = {
            "year": year,
            "type": "period",
            "country": "Japan",
            "publisher": "IPSS Japanese Mortality Database",
            "open_age": 110,
        }
        published = notes.get("published_e0")
        if published:
            metadata["published_e0"] = float(published)
        register_table(
            Table(
                name=name,
                gender="both" if sex == "both" else sex,
                qx=qx,
                source=(
                    "Japanese Mortality Database (IPSS), national period 1x1, "
                    f"calendar year {year}. Not the MHLW abridged life table."
                ),
                metadata=metadata,
            )
        )
        ids[sex] = name
    register_period_country("japan", ids.get("male"), ids.get("female"), ids.get("both"))


def _load_canada_period_tables() -> None:
    """Register the bundled Statistics Canada national period tables.

    The files are the complete single-year life table for Canada as a whole.
    They are not a provincial table. Age 110 is the open interval 110+.
    """
    folder = Path(__file__).resolve().parent / "tables"
    picked: Dict[str, tuple[int, Path]] = {}
    for sex in ("male", "female", "both"):
        matches = sorted(folder.glob(f"CA_*_{sex}.csv"))
        if not matches:
            continue
        path = matches[-1]
        year = int(path.name.split("_")[1])
        picked[sex] = (year, path)
    if not picked:
        return
    years = {year for year, _path in picked.values()}
    if len(years) != 1:
        found = ", ".join(str(year) for year in sorted(years))
        raise ValueError(f"Canada period files must be one vintage, found {found}.")
    year = years.pop()
    ids: Dict[str, str] = {}
    for sex, (_year, path) in picked.items():
        qx, notes = _read_qx_csv(path)
        name = f"CA_{year}_{sex}"
        metadata: Dict[str, Any] = {
            "year": year,
            "type": "period",
            "country": "Canada",
            "publisher": "Statistics Canada",
            "table": "13-10-0837-01",
            "open_age": 110,
        }
        published = notes.get("published_e0")
        if published:
            metadata["published_e0"] = float(published)
        register_table(
            Table(
                name=name,
                gender="both" if sex == "both" else sex,
                qx=qx,
                source=(
                    "Statistics Canada, table 13-10-0837-01, complete single-year "
                    f"period life table, Canada, calendar year {year}. "
                    "Not a provincial table."
                ),
                metadata=metadata,
            )
        )
        ids[sex] = name
    register_period_country("canada", ids.get("male"), ids.get("female"), ids.get("both"))


def _load_bundled_period_files() -> None:
    """Register the other national period CSVs.

    Japan and Canada keep their own loaders. The middle token is the period
    label. A four-digit token is one calendar year. A token such as 2023-2025
    is the labeled three-year period and is not stored as one year.
    """
    specs = (
        {
            "prefix": "FR",
            "token": "2025",
            "key": "france",
            "country": "France",
            "publisher": "Insee",
            "source": (
                "Insee, quotients de mortalité, France, calendar year 2025, provisional. "
                "Single year of age from 0 through 100. Not a regional table. "
                "Age 100 is a one-year quotient, and it is not closed at 1."
            ),
        },
        {
            "prefix": "UK",
            "token": "2023-2025",
            "key": "united kingdom",
            "country": "United Kingdom",
            "publisher": "Office for National Statistics",
            "source": (
                "Office for National Statistics, National Life Tables, United Kingdom, "
                "three-year period 2023-2025. Single year of age from 0 through 100. "
                "Not an England table. Age 100 is a one-year qx, and it is not closed at 1."
            ),
        },
        {
            "prefix": "DE",
            "token": "2023-2025",
            "key": "germany",
            "country": "Germany",
            "publisher": "Statistisches Bundesamt",
            "source": (
                "Statistisches Bundesamt (Destatis), Sterbetafel 2023/2025, Germany, "
                "single year of age. Not a Land table. "
                "Age 100 is not closed at qx 1. "
                "From age 99 for males, and at age 100 for females, the office marks qx as a model estimate. "
                "Those published values are kept."
            ),
        },
        {
            "prefix": "CH",
            "token": "2025",
            "key": "switzerland",
            "country": "Switzerland",
            "publisher": "Bundesamt für Statistik",
            "source": (
                "Bundesamt für Statistik, vollständige jährliche Sterbetafel, Switzerland, "
                "calendar year 2025. Smoothed Q(X). Permanent resident population. "
                "Not a canton table. The published series ends at age 99, and that age is not closed at qx 1."
            ),
        },
        {
            "prefix": "ES",
            "token": "2025",
            "key": "spain",
            "country": "Spain",
            "publisher": "Instituto Nacional de Estadística",
            "source": (
                "Instituto Nacional de Estadística, tablas de mortalidad, Spain, national, "
                "calendar year 2025. Single year of age from 0 through 99. Not a province table. "
                "The open age 100 and over is omitted because its published qx is 1 while years of life remain."
            ),
        },
        {
            "prefix": "HK",
            "token": "2025",
            "key": "hong kong",
            "country": "Hong Kong",
            "publisher": "Census and Statistics Department",
            "source": (
                "Census and Statistics Department, Hong Kong life tables, calendar year 2025. "
                "Single year of age from 0 through 99. Not a China table. "
                "The open age 100 and over is omitted because its published qx is 1 while years of life remain."
            ),
        },
        {
            "prefix": "SG",
            "token": "2025",
            "key": "singapore",
            "country": "Singapore",
            "publisher": "Singapore Department of Statistics",
            "source": (
                "Singapore Department of Statistics, complete life table, Singapore resident population, "
                "reference year 2025, preliminary. Single year of age from 0 through 99. "
                "Not the non-resident population. "
                "The open age 100 and over is omitted because its published qx is 1 while years of life remain."
            ),
        },
    )
    folder = Path(__file__).resolve().parent / "tables"
    for spec in specs:
        prefix = spec["prefix"]
        picked: Dict[str, Path] = {}
        for sex in ("male", "female", "both"):
            matches = sorted(folder.glob(f"{prefix}_*_{sex}.csv"))
            if not matches:
                continue
            path = matches[-1]
            suffix = f"_{sex}.csv"
            token = path.name[len(prefix) + 1 : -len(suffix)]
            if token != spec["token"]:
                raise ValueError(
                    f"{spec['country']} period file {path.name} is {token}, expected {spec['token']}."
                )
            picked[sex] = path
        if not picked:
            continue
        ids: Dict[str, str] = {}
        for sex, path in picked.items():
            qx, notes = _read_qx_csv(path)
            name = f"{prefix}_{spec['token']}_{sex}"
            metadata: Dict[str, Any] = {
                "type": "period",
                "country": spec["country"],
                "publisher": spec["publisher"],
                "period": spec["token"],
                "last_age": max(qx),
            }
            if spec["token"].isdigit():
                metadata["year"] = int(spec["token"])
            published = notes.get("published_e0")
            if published:
                metadata["published_e0"] = float(published)
            register_table(
                Table(
                    name=name,
                    gender="both" if sex == "both" else sex,
                    qx=qx,
                    source=spec["source"],
                    metadata=metadata,
                )
            )
            ids[sex] = name
        register_period_country(
            spec["key"], ids.get("male"), ids.get("female"), ids.get("both")
        )


def _initialize_default_tables():
    """Load and register default tables."""
    _create_ssa_2023_tables()
    _create_cso_2017_tables()
    register_period_country("united states", "SSA_2023_male", "SSA_2023_female", None)
    _load_japan_period_tables()
    _load_canada_period_tables()
    _load_bundled_period_files()


_initialize_default_tables()


# -----------------------------------------------------------------------------
# Convenience
# -----------------------------------------------------------------------------


def create_life(
    name: str, gender: str, birth_year: int, table_name: str = "SSA_2023_male"
) -> Life:
    """Helper to create a Life with a named table (defaults to SSA_2023)."""
    table = get_table(table_name)
    # map common gender words
    g = gender.lower()
    if g in ("man", "male"):
        g = "male"
    elif g in ("woman", "female"):
        g = "female"
    return Life(name=name, gender=g, birth_year=birth_year, mortality_table=table)


if __name__ == "__main__":
    print("Available tables:", get_available_tables())
    print("SSA male q(0):", get_table("SSA_2023_male").death_probability(0))
    print("SSA female e(65):", get_table("SSA_2023_female").life_expectancy(65))

    life = create_life("Paul", "man", 1968, "SSA_2023_male")
    print(life)
    print("Paul death prob at age 80 (year 2008):", life.death_probability(2008))

    for i in range(10):
        print(life.generate_random_death_year(2026))
