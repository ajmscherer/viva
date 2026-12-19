# Copyright (c) 2026 Alexandre Scherer
# See LICENSE and COMMERCIAL-LICENSE.md

"""
Viva Abstract Syntax Tree (AST) node definitions.

These classes are independent of any particular parser backend.
They represent the structured meaning of a Viva program.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any


@dataclass
class LifeDecl:
    name: str
    typ: str
    birth_year: int  # year only (MVP)
    mortality_table: str | None = (
        None  # e.g. "SSA_2023_male". The parser fills SSA when no clause is written.
    )
    country: str | None = None  # e.g. "Japan". Not combined with mortality or smoking.
    smoking: str | None = None  # "smoker" or "nonsmoker". Not yes, no, true, or false.


@dataclass
class EventDecl:
    name: str
    time_window: dict[str, Any] | None = None
    probability: dict[str, Any] | None = None


@dataclass
class FlowDecl:
    name: str
    amount: float  # dollars, already scaled (k/m applied); 0 when basis is wealth
    period: str | None = None  # "year" | "month" | None (one-time)
    modifiers: list[dict[str, Any]] = field(default_factory=list)
    basis: str = "absolute"  # "absolute" | "wealth"
    rate: float | None = None  # signed percent points when basis is wealth, e.g. -4.0
    # modifiers examples:
    # {"kind": "upon", "target": "child_birth"}
    # {"kind": "upon", "target": "Paul", "attr": "death"}
    # {"kind": "until", "target": "retirement"}   # event name
    # {"kind": "until", "target": 100000.0, "is_total": True}
    # {"kind": "for", "years": 20}
    # {"kind": "for", "life": True}
    # {"kind": "starting_at_age", "age": 80}
    # {"kind": "starting_at_age", "target": "Alex", "age": 65}
    # {"kind": "in_year", "year": 2028}   # one-time / point-in-time (mirror event absolute_year)
    # {"kind": "from_year", "year": 2027}
    # {"kind": "after_years", "years": 4}
    # {"kind": "until", "target": 2031, "is_year": True}  # from "until year" or "to year"
    # {"kind": "upon", "op": "earliest", "members": [{"kind": "event", "name": "sale"}, {"kind": "death", "target": "Paul"}]}
    # {"kind": "from_when", "op": "latest", "members": [{"kind": "year", "year": 2035}]}
    # {"kind": "from_event", "target": "retirement"}
    # {"kind": "inflation"}
    # {"kind": "rising", "rate": 2.0}


@dataclass
class Program:
    lives: list[LifeDecl] = field(default_factory=list)
    events: list[EventDecl] = field(default_factory=list)
    flows: list[FlowDecl] = field(default_factory=list)
