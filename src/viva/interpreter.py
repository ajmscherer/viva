# Copyright (c) 2026 Alexandre Scherer
# See LICENSE and COMMERCIAL-LICENSE.md

"""
Viva Interpreter.

Contains the simulation logic that turns a parsed Program AST
into a list of dated cash flow events.

This is separated from the parser so that different parsing backends
can be used while sharing the same execution/simulation engine.
"""

from __future__ import annotations

import random
from datetime import date
from typing import Any, Callable, get_args, get_origin, overload

from .nodes import FlowDecl, Program
from .life import Life, create_life

_PENDING = object()


class FlowEngine:
    """Returned by generateFlowEngine(). Provides access to the factored simulation model.

    Read-only properties:
      - params: dict of random variable names -> type
      - param_distribs: dict of rv_name -> callable(seed=None) -> value
      - getFlows: callable(dict or **kwargs) -> list[dict]
        (only accepts keys from .params with matching types; raises ValueError/TypeError otherwise)
      - drawParamRealization: callable(seed=None) -> dict
      - drawFlows: callable(seed=None) -> list[dict]
    """

    def __init__(
        self,
        params: dict[str, Any],
        param_distribs: dict[str, Callable[..., Any]],
        getFlows: Callable[..., list[dict[str, Any]]],
        drawParamRealization: Callable[..., dict[str, Any]],
        drawFlows: Callable[..., list[dict[str, Any]]],
    ):
        self._params = params
        self._param_distribs = param_distribs
        self._getFlows = getFlows
        self._drawParamRealization = drawParamRealization
        self._drawFlows = drawFlows

    @property
    def params(self) -> dict[str, Any]:
        return self._params

    @property
    def param_distribs(self) -> dict[str, Callable[..., Any]]:
        return self._param_distribs

    @property
    def getFlows(self) -> Callable[..., list[dict[str, Any]]]:
        return self._getFlows

    @property
    def drawParamRealization(self) -> Callable[..., dict[str, Any]]:
        return self._drawParamRealization

    @property
    def drawFlows(self) -> Callable[..., list[dict[str, Any]]]:
        return self._drawFlows


def _walk_year_members(node, resolve) -> None:
    """Resolve plan years stored on earliest/latest members."""
    if isinstance(node, dict):
        if node.get("kind") == "year" and isinstance(node.get("year"), int):
            node["year"] = resolve(node["year"], bool(node.pop("plan", False)))
        for value in node.values():
            _walk_year_members(value, resolve)
    elif isinstance(node, list):
        for item in node:
            _walk_year_members(item, resolve)


def _collect_aggregate_refs(node, lives: set[str], events: set[str]) -> None:
    if not isinstance(node, dict):
        return
    if node.get("kind") == "from_event" and isinstance(node.get("target"), str):
        events.add(node["target"])
    members = node.get("members")
    if not isinstance(members, list):
        return
    if node.get("op") not in ("earliest", "latest") and node.get("kind") not in (
        "earliest",
        "latest",
    ):
        return
    for member in members:
        if not isinstance(member, dict):
            continue
        kind = member.get("kind")
        if kind in ("death", "birth") and isinstance(member.get("target"), str):
            lives.add(member["target"])
        elif kind == "event" and isinstance(member.get("name"), str):
            events.add(member["name"])


def _aggregate_dependencies(ev) -> list[str]:
    tw = ev.time_window or {}
    kind = tw.get("kind")
    deps: list[str] = []
    if kind in ("earliest", "latest") or tw.get("op") in ("earliest", "latest"):
        for member in tw.get("members") or []:
            if isinstance(member, dict) and member.get("kind") == "event":
                name = member.get("name")
                if isinstance(name, str):
                    deps.append(name)
    if kind == "after_event":
        base = tw.get("event")
        if isinstance(base, str):
            deps.append(base)
    return deps


def _reject_aggregate_cycles(program: Program) -> None:
    events = {ev.name: ev for ev in program.events}
    aggregates = [
        ev.name
        for ev in program.events
        if (ev.time_window or {}).get("kind") in ("earliest", "latest")
    ]
    color: dict[str, int] = {}

    def visit(name: str) -> None:
        if name not in events:
            return
        state = color.get(name, 0)
        if state == 1:
            raise ValueError(f"Circular earliest/latest reference involving '{name}'")
        if state == 2:
            return
        color[name] = 1
        for dep in _aggregate_dependencies(events[name]):
            visit(dep)
        color[name] = 2

    for name in aggregates:
        visit(name)


def _reject_aggregate_probability(program: Program) -> None:
    for ev in program.events:
        tw = ev.time_window or {}
        if tw.get("kind") not in ("earliest", "latest"):
            continue
        prob = ev.probability or {}
        if prob.get("pct", 100.0) < 100.0 or prob.get("kind") == "per_year":
            raise ValueError(
                f"Event '{ev.name}' is derived from {tw.get('kind')} "
                "and cannot have its own probability"
            )


def _validate_program(program: Program) -> None:
    """Semantic validation of the parsed program.

    Checks that all referenced lives and events actually exist.
    Raises ValueError with a clear message on problems.
    """
    declared_lives = {ld.name for ld in program.lives}
    declared_events = {ev.name for ev in program.events}

    referenced_lives: set[str] = set()
    referenced_events: set[str] = set()

    # Collect references from event time windows
    for ev in program.events:
        tw = ev.time_window or {}
        kind = tw.get("kind")
        if kind == "after_event":
            tgt = tw.get("target")
            attr = tw.get("attr")
            evt = tw.get("event")
            if attr in ("death", "birth") and tgt:
                referenced_lives.add(tgt)
            elif evt:
                referenced_events.add(str(evt))
        elif kind == "absolute_life":
            tgt = tw.get("target")
            if tgt:
                referenced_lives.add(tgt)
        elif kind in ("at_age", "starting_at_age"):
            tgt = tw.get("target")
            if tgt:
                referenced_lives.add(tgt)
        _collect_aggregate_refs(tw, referenced_lives, referenced_events)

    # Collect references from flow modifiers
    for fl in program.flows:
        for m in fl.modifiers:
            kind = m.get("kind")
            tgt = m.get("target")
            attr = m.get("attr")

            if attr in ("death", "birth") and isinstance(tgt, str):
                referenced_lives.add(tgt)
            elif kind == "upon" and not attr and isinstance(tgt, str):
                referenced_events.add(tgt)
            elif (
                kind == "until"
                and not m.get("is_year")
                and not m.get("is_total")
                and isinstance(tgt, str)
            ):
                referenced_events.add(tgt)
            elif kind == "from_event" and isinstance(tgt, str):
                referenced_events.add(tgt)
            elif kind == "starting_at_age" and isinstance(tgt, str):
                referenced_lives.add(tgt)
            _collect_aggregate_refs(m, referenced_lives, referenced_events)

    # Report errors
    for ref in referenced_lives:
        if ref not in declared_lives:
            raise ValueError(f"Undeclared life referenced: '{ref}'")

    for ref in referenced_events:
        if ref not in declared_events:
            raise ValueError(f"Undeclared event referenced: '{ref}'")

    for fl in program.flows:
        _validate_flow_timing(fl)
        _validate_flow_wealth(fl)
        _validate_flow_growth(fl)

    _reject_aggregate_probability(program)
    _reject_aggregate_cycles(program)


def _flow_has_range_or_recurrence(flow: FlowDecl) -> bool:
    """True when from_year starts a recurring stream or explicit duration window."""
    if flow.period is not None:
        return True
    for m in flow.modifiers:
        kind = m.get("kind")
        if kind in ("for", "after_years"):
            return True
        if kind == "until" and not m.get("is_total"):
            return True
    return False


def _validate_flow_timing(flow: FlowDecl) -> None:
    """Reject bare 'from year YYYY' on one-time flows; prefer 'in year YYYY'."""
    has_from_year = any(m.get("kind") == "from_year" for m in flow.modifiers)
    if has_from_year and not _flow_has_range_or_recurrence(flow):
        raise ValueError(
            f"Flow '{flow.name}': 'from year YYYY' starts a recurring flow or range; "
            "for a one-time flow use 'in year YYYY' (or 'in YYYY')"
        )


def _validate_flow_wealth(flow: FlowDecl) -> None:
    """A percentage of wealth has no dollar base for growth or a dollar cap."""
    if flow.basis != "wealth":
        return
    if any(m.get("kind") == "inflation" for m in flow.modifiers):
        raise ValueError(
            f"Flow '{flow.name}': 'with inflation' does not apply to a percentage of wealth. "
            "Opening wealth is already the portfolio value."
        )
    if any(m.get("kind") == "rising" for m in flow.modifiers):
        raise ValueError(
            f"Flow '{flow.name}': 'rising N% per year' does not apply to a percentage of wealth."
        )
    if any(m.get("kind") == "until" and m.get("is_total") for m in flow.modifiers):
        raise ValueError(
            f"Flow '{flow.name}': 'until N total' cannot cap a percentage of wealth. "
            "The dollars are not known until the portfolio value is known."
        )


def _validate_flow_growth(flow: FlowDecl) -> None:
    """Growth clauses belong on multi-year flows, and only one rule at a time."""
    if flow.basis == "wealth":
        return
    rising = [m for m in flow.modifiers if m.get("kind") == "rising"]
    indexed = [m for m in flow.modifiers if m.get("kind") == "inflation"]
    if not rising and not indexed:
        return
    if rising and indexed:
        raise ValueError(
            f"Flow '{flow.name}': use either 'with inflation' or 'rising N% per year'"
        )
    if flow.period is None:
        raise ValueError(
            f"Flow '{flow.name}': 'with inflation' and 'rising N% per year' "
            "apply to a flow that repeats. A one-time flow keeps its written amount."
        )
    if any(m.get("kind") == "until" and m.get("is_total") for m in flow.modifiers):
        raise ValueError(
            f"Flow '{flow.name}': 'until N total' cannot be combined with "
            "'with inflation' or 'rising N% per year'"
        )


def generateFlowEngine(
    source: str,
    *,
    start_year: int = 2025,
    horizon_years: int = 40,
) -> FlowEngine:
    """
    Parse the given Viva source and return a FlowEngine object.

    The returned FlowEngine has read-only properties:
      - params: dict of random variable names -> type
      - param_distribs: dict of rv_name -> callable(seed=None) -> value
      - getFlows: callable(dict or **kwargs) -> list[dict]
        (validates against .params; raises on unknown keys or bad types)
      - drawParamRealization: callable(seed=None) -> dict
      - drawFlows: callable(seed=None) -> list[dict]

    This is the preferred interface for using the factored simulation model.
    """
    # Lazy import to avoid circular dependency with parser.py facade
    from .parser import parse

    program: Program = parse(source)
    _validate_program(program)

    # `plan year N` and a bare year below 100 are start_year + (N - 1).
    # A bare year of 100 or more stays a calendar year.
    def _resolve_year(y, plan=False):
        if isinstance(y, int) and (plan or y < 100):
            return start_year + (y - 1)
        return y

    for ev in program.events:
        _walk_year_members(ev.time_window, _resolve_year)
        if ev.time_window and ev.time_window.get("kind") == "absolute_year":
            y = ev.time_window.get("year")
            ev.time_window["year"] = _resolve_year(y, bool(ev.time_window.pop("plan", False)))

    for fl in program.flows:
        _walk_year_members(fl.modifiers, _resolve_year)
        for m in fl.modifiers:
            if m.get("kind") in ("from_year", "in_year"):
                m["year"] = _resolve_year(m.get("year"), bool(m.pop("plan", False)))
            elif m.get("kind") == "until" and m.get("is_year"):
                m["target"] = _resolve_year(m.get("target"), bool(m.pop("plan", False)))

    # Create Life objects
    life_objs: dict[str, Life] = {}
    for ld in program.lives:
        tname = ld.mortality_table
        if not tname or tname == "SSA_2023":
            g = ld.typ.lower()
            tname = "SSA_2023_female" if g in ("woman", "female") else "SSA_2023_male"
        life_objs[ld.name] = create_life(ld.name, ld.typ, ld.birth_year, tname)

    lives = life_objs

    # Map from stochastic event name to its fixed year (for absolute_year cases)
    fixed_event_years: dict[str, int] = {}
    for ev in program.events:
        tw = ev.time_window or {}
        if tw.get("kind") == "absolute_year":
            y = tw.get("year")
            fixed_event_years[ev.name] = int(y) if y is not None else 0

    # --- Discover random parameters (params) ---
    params: dict[str, Any] = {}
    distrib: dict[str, Callable[..., Any]] = {}

    # 1. Death years for each life (always considered random via mortality table)
    for lname, life in lives.items():
        rv_name = f"{lname}_death"
        params[rv_name] = int

        def _make_death_distrib(life_obj=life, life_name=lname):
            def _sample(seed: int | None = None):
                rng = random.Random(seed)
                dseed = rng.randint(0, 2**32 - 1)
                death_start = max(start_year, life_obj.birth_year)
                return life_obj.generate_random_death_year(
                    start_year=death_start, seed=dseed
                )

            return _sample

        distrib[rv_name] = _make_death_distrib()

    # 2. Stochastic events (the value stored in realizations / passed to getFlows)
    # - relative_future → int | None   (the year it fires, or None)
    # - all other stochastic (absolute_year<100%, after_event<100%, pure prob) → bool (did it fire?)
    for ev in program.events:
        tw = ev.time_window or {}
        prob = (ev.probability or {}).get("pct", 100.0)
        kind = tw.get("kind")

        is_stochastic = False
        if prob < 100.0:
            is_stochastic = True
        if kind in ("relative_future",):
            is_stochastic = True

        if is_stochastic:
            rv_name = ev.name

            if kind == "relative_future":
                # distrib directly returns the year it fires, or None
                params[rv_name] = int | None
            else:
                # absolute_year (stoch), after_event (stoch), "probability X% per year",
                # etc.  → the realization is a bool "did the event fire?"
                params[rv_name] = bool

            def _make_event_distrib(p=prob, tw_kind=kind, tw=tw):
                def _sample(seed: int | None = None):
                    rng = random.Random(seed)
                    if tw_kind == "relative_future":
                        n = tw.get("years", 0)
                        for i in range(n):
                            y = start_year + i
                            if rng.random() < (p / 100.0):
                                return y
                        return None
                    if tw_kind == "absolute_year":
                        return rng.random() < (p / 100.0)
                    return rng.random() < (p / 100.0)

                return _sample

            distrib[rv_name] = _make_event_distrib()

    def _type_matches(val: Any, expected: Any) -> bool:
        """Runtime type check for values passed via getFlows against .params types.

        Supports the simple types we declare: int, bool, int | None (and similar unions).
        """
        if expected is int:
            # bool is subclass of int; exclude it for death-year params etc.
            return isinstance(val, int) and not isinstance(val, bool)
        if expected is bool:
            return isinstance(val, bool)

        # Handle union types like int | None
        origin = get_origin(expected)
        if origin is not None:
            for arg in get_args(expected):
                if arg is type(None):
                    if val is None:
                        return True
                elif _type_matches(val, arg):
                    return True
            return False

        try:
            return isinstance(val, expected)
        except TypeError:
            return False

    # --- Define the flows function (deterministic given realizations) ---
    @overload
    def flows(realizations: dict[str, Any]) -> list[dict[str, Any]]: ...

    @overload
    def flows(**realizations: Any) -> list[dict[str, Any]]: ...

    def flows(
        realizations: dict[str, Any] | None = None, **kwargs: Any
    ) -> list[dict[str, Any]]:
        """
        Given a dictionary of realized random values (keys match params in .params),
        return the list of dated cash flows.

        Also supports keyword arguments directly for convenience:

            engine.getFlows({"life_death": 2075, "uni": 2032})
            engine.getFlows(life_death=2075, uni=2032)
            engine.getFlows(**my_realization_dict)

        Both calling styles are supported (and can be mixed; kwargs override).

        Unknown keys or values of the wrong type raise ValueError / TypeError.
        """
        if realizations is None:
            realizations = kwargs
        elif kwargs:
            realizations = {**realizations, **kwargs}

        # Validate provided realizations: keys must exist in params and values must have
        # the declared type. (Unknown keys or wrong types are programmer errors.)
        for rv_name, value in realizations.items():
            if rv_name not in params:
                valid = ", ".join(sorted(params.keys()))
                raise ValueError(
                    f"Unknown parameter '{rv_name}' passed to getFlows(). "
                    f"Valid parameters are: {valid}"
                )
            expected = params[rv_name]
            if not _type_matches(value, expected):
                raise TypeError(
                    f"getFlows() parameter '{rv_name}' got {value!r} "
                    f"(type {type(value).__name__}), expected {expected}"
                )

        deaths: dict[str, int] = {}
        realized: dict[str, int] = {}

        # 1. Deterministic absolute-year events (no RV exposed, prob==100%) are always realized.
        for ev_name, y in fixed_event_years.items():
            if ev_name not in params or params.get(ev_name) is not bool:
                realized[ev_name] = y

        # 2. Apply caller-provided realizations (stoch deaths + stoch events)
        for rv_name, value in realizations.items():
            if rv_name.endswith("_death"):
                life_name = rv_name[:-6]
                deaths[life_name] = value
            else:
                if isinstance(value, bool):
                    if value and rv_name in fixed_event_years:
                        realized[rv_name] = fixed_event_years[rv_name]
                else:
                    if value is not None:
                        realized[rv_name] = value

        # 3. Resolve ages, births, deaths, after-chains, and earliest/latest.
        events_by_name = {ev.name: ev for ev in program.events}
        done_absent: set[str] = set()
        fired = {
            rv_name
            for rv_name, value in realizations.items()
            if isinstance(value, bool) and value
        }

        def _event_year(name: str):
            if name in realized:
                return realized[name]
            if name in done_absent:
                return None
            ev = events_by_name.get(name)
            if ev is None:
                return None
            kind = (ev.time_window or {}).get("kind")
            if kind not in ("earliest", "latest", "after_event"):
                return None
            pct = (ev.probability or {}).get("pct", 100.0)
            if pct < 100.0 and name not in fired:
                return None
            return _PENDING

        def _member_year(member: dict):
            kind = member.get("kind")
            if kind == "year":
                year = member.get("year")
                return year if isinstance(year, int) else None
            if kind == "birth":
                life = lives.get(member.get("target"))
                return None if life is None else life.birth_year
            if kind == "death":
                return deaths.get(member.get("target"))
            if kind == "event":
                name = member.get("name")
                return _event_year(name) if isinstance(name, str) else None
            return None

        def _reduce(spec: dict):
            years: list[int] = []
            for member in spec.get("members") or []:
                year = _member_year(member)
                if year is _PENDING:
                    return _PENDING
                if isinstance(year, int):
                    years.append(year)
            if not years:
                return None
            op = spec.get("op") or spec.get("kind")
            return min(years) if op == "earliest" else max(years)

        def _after_base(tw: dict):
            if tw.get("op") in ("earliest", "latest"):
                return _reduce(tw)
            if tw.get("attr") == "death":
                tgt = tw.get("target")
                return deaths.get(tgt) if isinstance(tgt, str) else None
            if tw.get("attr") == "birth":
                tgt = tw.get("target")
                if isinstance(tgt, str) and tgt in lives:
                    return lives[tgt].birth_year
                return None
            tevt = tw.get("event")
            if isinstance(tevt, str):
                return _event_year(tevt)
            return None

        def _try_resolve_event(ev):
            if ev.name in realized or ev.name in done_absent:
                return False
            tw = ev.time_window or {}
            kind = tw.get("kind")

            if kind == "at_age":
                if lives:
                    age = int(tw.get("age", 0))
                    if "target" in tw:
                        tgt = tw["target"]
                        life = lives.get(tgt) or next(iter(lives.values()))
                    else:
                        life = next(iter(lives.values()))
                    y = life.birth_year + age
                    realized[ev.name] = y
                    return True
            elif kind == "starting_at_age":
                if lives:
                    age = int(tw.get("age", 0))
                    if "target" in tw:
                        tgt = tw["target"]
                        life = lives.get(tgt) or next(iter(lives.values()))
                    else:
                        life = next(iter(lives.values()))
                    y = life.birth_year + age
                    realized[ev.name] = y
                    return True
            elif kind == "absolute_life":
                tgt = tw.get("target")
                attr = tw.get("attr")
                if attr == "birth" and tgt in lives:
                    realized[ev.name] = lives[tgt].birth_year
                    return True
                if attr == "death" and tgt in deaths:
                    realized[ev.name] = deaths[tgt]
                    return True
            elif kind == "after_event":
                base = _after_base(tw)
                if base is _PENDING:
                    return False
                if isinstance(base, int):
                    realized[ev.name] = base + int(tw.get("years", 0))
                    return True
                done_absent.add(ev.name)
                return False
            elif kind in ("earliest", "latest"):
                year = _reduce(tw)
                if year is _PENDING:
                    return False
                if isinstance(year, int):
                    realized[ev.name] = year
                    return True
                done_absent.add(ev.name)
                return False
            return False

        for _ in range(len(program.events) + 1):
            progress = False
            for ev in program.events:
                if ev.name in realized or ev.name in done_absent:
                    continue
                pct = (ev.probability or {}).get("pct", 100.0)
                if pct < 100.0 and ev.name not in fired:
                    continue
                before = len(done_absent)
                if _try_resolve_event(ev) or len(done_absent) != before:
                    progress = True
            if not progress:
                break

        out: list[dict] = []

        def _get_trigger_year(flow):
            starts: list[int] = []
            has_explicit_start = False
            for m in flow.modifiers:
                if m["kind"] == "upon":
                    has_explicit_start = True
                    if m.get("op") in ("earliest", "latest"):
                        year = _reduce(m)
                        if isinstance(year, int):
                            starts.append(year)
                        continue
                    tgt = m.get("target")
                    if m.get("attr") == "death":
                        if tgt in deaths:
                            dy = deaths[tgt]
                            if dy >= start_year:
                                starts.append(dy)
                    elif m.get("attr") == "birth":
                        if tgt in lives:
                            by = lives[tgt].birth_year
                            if by >= start_year:
                                starts.append(by)
                    else:
                        if tgt in realized:
                            starts.append(realized[tgt])
                elif m["kind"] in (
                    "from_year",
                    "in_year",
                    "from_death",
                    "from_birth",
                    "from_event",
                    "from_when",
                ):
                    has_explicit_start = True
                    if m["kind"] in ("from_year", "in_year"):
                        starts.append(m["year"])
                    elif m["kind"] == "from_event":
                        tgt = m.get("target")
                        if isinstance(tgt, str) and tgt in realized:
                            starts.append(realized[tgt])
                    elif m["kind"] == "from_when":
                        year = _reduce(m)
                        if isinstance(year, int):
                            starts.append(year)
                    elif m["kind"] == "from_death":
                        tgt = m.get("target")
                        if m.get("attr") == "death" and tgt in deaths:
                            dy = deaths[tgt]
                            if dy >= start_year:
                                starts.append(dy)
                    elif m["kind"] == "from_birth":
                        tgt = m.get("target")
                        if m.get("attr") == "birth" and tgt in lives:
                            starts.append(lives[tgt].birth_year)

            if not starts:
                if not has_explicit_start:
                    starts = [start_year]
                else:
                    starts = []
            after = None
            for m in flow.modifiers:
                if m["kind"] == "after_years":
                    after = m["years"]
                    break
            if after is not None:
                starts = [s + after for s in starts]
            for m in flow.modifiers:
                if m["kind"] == "starting_at_age":
                    target = m.get("target")
                    life = None
                    if isinstance(target, str):
                        life = lives.get(target)
                    elif lives:
                        life = list(lives.values())[0]
                    if life is not None:
                        birth = getattr(life, "birth_year", getattr(life, "born", 0))
                        offset_y = birth + int(m["age"])
                        starts = [max(s, offset_y) for s in starts]
            return starts

        def _get_end_year(flow, s_year):
            for m in flow.modifiers:
                if m["kind"] == "for":
                    if m.get("life"):
                        life_name = None
                        for mm in flow.modifiers:
                            if mm.get("target") in deaths:
                                life_name = mm["target"]
                                break
                        if life_name is None and lives:
                            life_name = list(lives.keys())[0]
                        if life_name in deaths:
                            return deaths[life_name]
                        return s_year + 100
                    if "years" in m:
                        return s_year + m["years"] - 1
                if m["kind"] == "until":
                    if m.get("is_total"):
                        return None
                    if m.get("op") in ("earliest", "latest"):
                        year = _reduce(m)
                        return year if isinstance(year, int) else None
                    tgt = m.get("target")
                    if m.get("is_year"):
                        return tgt
                    if m.get("attr") == "death":
                        if isinstance(tgt, str) and tgt in deaths:
                            return deaths[tgt]
                        return None
                    elif m.get("attr") == "birth":
                        if isinstance(tgt, str) and tgt in lives:
                            return lives[tgt].birth_year
                        return None
                    if isinstance(tgt, str) and tgt in realized:
                        return realized[tgt]
                    if isinstance(tgt, str) and tgt in deaths:
                        return deaths[tgt]
            return None

        for flow in program.flows:
            starts = _get_trigger_year(flow)
            wealth = flow.basis == "wealth"
            base_amt = 0.0 if wealth else flow.amount
            wealth_rate = (float(flow.rate or 0.0) / 100.0) if wealth else None
            if flow.period == "month":
                base_amt *= 12.0
                if wealth_rate is not None:
                    wealth_rate *= 12.0

            is_cap = any(
                m.get("is_total") for m in flow.modifiers if m["kind"] == "until"
            )
            cap_val = None
            for m in flow.modifiers:
                if m.get("is_total"):
                    cap_val = m["target"]
                    break

            one_time = flow.period is None
            rising = next(
                (m for m in flow.modifiers if m.get("kind") == "rising"), None
            )
            indexed = any(m.get("kind") == "inflation" for m in flow.modifiers)
            growth = float(rising["rate"]) / 100.0 if rising is not None else None

            for s in starts:
                end = _get_end_year(flow, s)
                cumul = 0.0
                y = max(s, start_year)
                horizon_end = start_year + horizon_years
                while y < horizon_end and (end is None or y <= end):
                    amt = base_amt
                    if growth is not None:
                        amt = base_amt * (1.0 + growth) ** (y - s)
                    if is_cap and cap_val is not None and cumul + abs(amt) > cap_val:
                        break
                    if wealth:
                        row = {
                            "date": date(y, 1, 1),
                            "name": flow.name,
                            "currency": "USD",
                            "basis": "wealth",
                            "rate": float(wealth_rate or 0.0),
                        }
                    else:
                        row = {
                            "date": date(y, 1, 1),
                            "name": flow.name,
                            "amount": float(amt),
                            "currency": "USD",
                        }
                        if indexed:
                            row["index"] = "inflation"
                            row["series_start"] = int(s)
                    out.append(row)
                    cumul += abs(amt) if is_cap else 0.0
                    if one_time:
                        break
                    y += 1

        out.sort(key=lambda e: (e["date"], e["name"], -e.get("amount", 0.0)))
        return out

    def draw_realizations(seed: int | None = None):
        """Draw a full set of realizations. If seed given, derive independent sub-seeds for each RV."""
        if seed is None:
            return {rv: distrib[rv](seed=None) for rv in params}
        master = random.Random(seed)
        out = {}
        for rv_name in params:
            subseed = master.randint(0, 2**32 - 1)
            out[rv_name] = distrib[rv_name](seed=subseed)
        return out

    def draw_flows(seed: int | None = None) -> list[dict]:
        """Convenience: draw realizations then compute flows. Seed controls whole draw."""
        kwargs = draw_realizations(seed)
        return flows(kwargs)

    return FlowEngine(
        params=params,
        param_distribs=distrib,
        getFlows=flows,
        drawParamRealization=draw_realizations,
        drawFlows=draw_flows,
    )
