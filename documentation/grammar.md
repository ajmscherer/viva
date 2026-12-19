# Viva Grammar (Draft - June 2026)

This is an initial formal grammar for Viva, expressed in a PEG/EBNF-like notation for clarity. It is derived directly from the examples and description in the original (private) genesis document. The full history is in the private `viva_original` repository.

The grammar will be refined iteratively as we implement the parser and add more examples.

## High-Level Structure

A Viva program is a sequence of declarations (in any order, though typically lives first, then events, then flows).

```
program        = declaration+
declaration    = life_decl | event_decl | flow_decl
```

## Life Declarations

```
life_decl      = ("life" | "person") ":" life_name "," life_type "," "born" year ( "," life_option )?
life_name      = identifier
life_type      = "man" | "woman" | "person" | identifier   ; extensible
year           = YEAR
life_option    = mortality | country | smoking             ; at most one
mortality      = "mortality" "=" name   ; e.g. mortality = SSA_2023_female
country        = "country" "=" name     ; e.g. country = Japan
smoking        = "smoking" "=" name     ; smoker or nonsmoker
; if omitted, SSA 2023 for that sex is assigned during parsing
; woman and female use SSA_2023_female. Every other type uses SSA_2023_male.
; country = Japan uses the bundled IPSS period table for that sex.
; country = Canada uses the bundled Statistics Canada 2024 period table for that sex.
; country = France uses the bundled Insee 2025 period table. A person uses the male table.
; country = "United Kingdom" uses the bundled ONS 2023-2025 period table. A person uses the male table. England is not that table.
; country = Germany uses the bundled Destatis 2023/2025 period table. A person uses the male table.
; country = Switzerland uses the bundled BFS 2025 period table through age 99. A person uses the male table.
; country = Spain uses the bundled INE 2025 national period table through age 99. A person uses the both-sexes table.
; country = "Hong Kong" uses the bundled C&SD 2025 period table through age 99. A person uses the male table.
; country = Singapore uses the bundled SingStat 2025 preliminary period table through age 99. A person uses the both-sexes table.
; Belgium, Italy, Chile, South Korea, and Taiwan are recognized and refused.
; country = "United States", US, or USA uses the SSA 2023 tables.
; A country with no bundled period table is an error. It does not use SSA.
; smoking = smoker or nonsmoker selects an official 2017 CSO ultimate table.
; Those tables are not bundled, so the clause is an error. yes, no, true, and false are rejected.
; Omit smoking to keep the population table. Do not combine country and smoking.
```

Example:
```
life: Paul, man, born 2005
person: Paul, man, born 2005
life: Aiko, woman, born 1968, country = Japan
life: Pat, man, born 1968, smoking = nonsmoker
life: Pat, woman, born 1968, mortality = SSA_2023_female
```

## Event Declarations

```
event_decl     = "event:" event_name "," time_window "," probability
event_name     = identifier
time_window    = aggregate_time | relative_future | absolute_year | at_age | after_event | starting_at_age | life_ref
aggregate_time = ("earliest" | "latest") "of" time_list
time_list      = simple ("and" simple)+
               | "(" simple ("," simple)+ ")"
               | "(" simple ("," simple)* ","? "and" simple ")"
simple         = event_name | life_ref | year_spec
               ; at least two members. Commas are legal only inside the parentheses.
relative_future = "in" "the" "next" number "years"
absolute_year   = "in" year | "in" year_spec | year_spec
at_age          = "at" "age" number
after_event     = ("in" number "years" | number "years") "after" (event_name | life_ref)
starting_at_age = "starting" "at" "age" number
year            = number   ; birth years, and bare "in 2028". A birth year stays a calendar year.
year_spec       = "plan" "year" number | "year" number
               ; plan year N is always the Nth year of the run, N from 1 to 100
               ; (start_year + N - 1), including plan year 100.
               ; year N below 100 is still a plan year, so older programs keep running.
               ; year N of 100 or more is a calendar year, such as year 2035.
probability    = "uniform annual probability" number "%" | "with probability" number "%" | ...
```

Example:
```
event: child_birth, in the next 10 years, uniform annual probability 80%
```

## Flow Declarations

```
flow_decl      = "flow:" flow_name "," amount "," trigger "," duration?
flow_name      = identifier
amount         = absolute_amount | wealth_amount
absolute_amount = signed_number unit? frequency?   ; e.g. -20k per year , -20k annually , 1k monthly
wealth_amount   = signed_number "%" "of" "wealth" frequency?   ; e.g. -4% of wealth per year , -10% of wealth
unit           = "k" | "m" | ...       ; thousands, millions; parser normalizes to base currency units
trigger        = "upon" (event_ref | life_ref ( "." | "'s" ) ( "death" | "birth" )) | "recurring" period
duration       = "for" number "years" | "for" "life" | "until" (event_ref | life_ref ( "." | "'s" ) ( "death" | "birth" )) | "until" number unit "total" | ...   ; "until 100k total" is cumulative cap; "for life" = until death of relevant life
period         = "per month" | "per year" | "monthly" | "annually" | ...   ; "per month" assumes 1st of the month unless otherwise specified
; "monthly" and "annually" are synonyms for "per month" and "per year"
; from/until compact: from year X (to | until) year Y ; from year X (for | until) ...
; earliest/latest: earliest of A and B and C
;                  latest of (A, B, and C) | (A, B, C) | (A, B and C)
; Amounts support words: thousand/k , million/m , billion/b , trillion/t (case-insensitive)
event_ref      = identifier
life_ref       = identifier
signed_number  = ("+" | "-")? number
number         = digit+ ("." digit+)?
identifier     = bare_name | quoted_name | bracket_name
bare_name      = [a-zA-Z0-9_][a-zA-Z0-9_]*
quoted_name    = '"' interior '"'
bracket_name   = "[" interior "]"
; interior starts and ends with a Unicode letter, digit, or underscore.
; A space, an apostrophe (' or ’), or a hyphen may sit between those characters.
; A quote, a square bracket, a newline, or another symbol is not allowed.
; The delimiters are not stored. Either delimiter around the same interior is
; the same name, in Unicode NFC. A bare name is unchanged.
```

Examples:
```
flow: child_expense, -20k, upon child_birth, for 20 years
flow: saving, 1k per month
flow: insurance, 1m, upon Paul.death
flow: allowance, 5k annually, from Paul's birth
flow: payout, 1m, from year 2027 until year 2029
flow: phase, 1k per year, from plan year 3 to plan year 5
flow: bonus, 10k, upon earliest of sale and ipo
event: FirstToDie, latest of (John's death, Lucy's death, and Marcia's death)
flow: big, 3 million per year
flow: retirement_spend, -4% of wealth per year, from plan year 16, for 30 years
flow: bequest, -10% of wealth, upon death
```

## Comments and Whitespace

```
comment        = "#" .* 
whitespace     = (space | tab | newline | comment)+
```

## Notes / Open Questions for Grammar

- **Dates (MVP simplified)**: Bare year only (e.g. `born 2005`, `in 2028`, `year 2025`). The interpreter resolves every transaction to January 1 of that year (`date(year, 1, 1)` from datetime). This lets us get a working parser + interpreter quickly.
  - Deferred (full spec preserved in roadmap.md "Deferred / Future Requirements"): any common formats (mm/dd/yyyy, "April 3, 2019", etc.), per-month day defaults (1st unless specified), ambiguity warnings for mm/dd vs dd/mm, natural language dates, full date objects with month/day.
- Amounts: Support k/m scaling (e.g. 20k, 1.5m), signs (+/-), decimals (1.5k). MVP: all USD (see currency field in output). Multicurrency deferred.
- Probabilities: "uniform annual probability N%", "probability 5% per year", "probability 100%". Richer distributions later?
- Multiple lives: Reference attributes (Paul.death / Paul's death, Baby.birth / Baby's birth), scoped age like "at age 18 for Child". Birth is deterministic (exact born year); death is stochastic (mortality table).
- Time model: Currently discrete years (MVP). Finer granularity + continuous later.
- Plan years: `plan year N` (N from 1 to 100) is the Nth year of the run (`start_year + (N-1)`). A bare `year N` below 100 is still that plan year. A bare `year N` of 100 or more, such as `year 2035`, is a calendar year. A birth year stays a calendar year. `plan year 2035` is rejected.
- "per month" / periods (MVP): Grammar accepts "per month", "per year". Interpreter emits one yearly entry (Jan 1) per recurrence year. "until 100k total" (cumulative cap) and "for life" also appear in examples and must be supported in duration.
- "until 100k total" and "for life": Extend duration production beyond "for N years" | "until event".
- Identifiers: Case sensitive? Reserved words?
- Big numbers: k/thousand, m/million, b/billion, t/trillion (case-insensitive, attached or word form) normalized by parser.
- Output model: list[dict['date': date (Jan1 of year), 'name': str, 'amount': float, 'currency': 'USD']]  (MVP)

## Visual Diagram

The grammar can be visualized as a hierarchical mindmap diagram.

**Interactive version (Mermaid):**

```mermaid
mindmap
  root((Viva Grammar))
    Program
      one or more declarations
    Declaration
      Life Declaration
        life or person, name, type, born year, then at most one clause
        an omitted clause uses SSA 2023 for that sex
        country = Japan uses the bundled Japanese period table
        country = Canada uses the bundled Canadian period table
        country = France, the United Kingdom, Germany, Switzerland, Spain, Hong Kong, or Singapore uses that bundled period table
        country = US uses SSA 2023
        smoking = smoker or nonsmoker needs an official table that is not bundled
        mortality = Name pins that table
      Event Declaration
        event, name, time window, probability
      Flow Declaration
        flow, name, amount, trigger, optional duration
    Life Declaration Details
      life_name
        identifier
      life_type
        man, woman, person, or identifier
      date
        year, MVP simplification
          bare year e.g. 2005 or 2028
          plan year N is the Nth year of the run
          year 2035 is a calendar year
          a bare year below 100 is still a plan year
          resolves to 1 January of that year
          full dates, natural language, and month or day warnings are deferred. See roadmap
    Event Declaration Details
      event_name
        identifier
      time_window
        earliest of, latest of, relative future, absolute year, at age, after event, or starting at age
          e.g. earliest of sale and ipo
          e.g. latest of John.death and Lucy.death
          e.g. in the next 10 years, in 2028, year 2025, at age 65, in 3 years after start, starting at age 80
      probability
        uniform annual probability N percent
        or with probability N percent
    Flow Declaration Details
      flow_name
        identifier
      amount
        signed_number with optional unit
      unit
        k, m, etc.
      trigger
        upon event_ref
        upon life_ref.death or life_ref.birth, including the possessive form
        upon earliest of several times
        upon latest of several times
        recurring period
      duration and windows, MVP
        for N years, for life, until an event, or until N k or m total
        from year YYYY, from plan year N, for N years, until year YYYY, or to year YYYY
        from or until earliest of several times
        from or until latest of several times
        after N years, for M years
        N years after earliest of several times
        N years after latest of several times
          until 100k total stops after the cumulative amount is reached
          for life is supported in the interpreter later
          from year X for N years, and after N years for M years, are supported for deterministic windows
      period, MVP
        per month or per year
          interpreter emits one entry per year, on 1 January, for now
          full per-period dated entries and a 1st-of-month default are deferred. See roadmap
      event_ref
        identifier
      life_ref
        identifier
      signed_number
        optional sign plus number
      number
        digits with optional decimal part
      identifier
        bare name, or the same interior in quotes or square brackets
        spaces, accents, and other letters only inside the delimiters
    Whitespace and Comments
      comment starts with hash
      whitespace includes spaces, tabs, newlines, comments
```

**Static image version:**

![Viva Grammar Diagram](grammar-diagram.png)

To view/edit the interactive diagram:
- Paste the Mermaid code into https://mermaid.live
- Or open `grammar-diagram.mmd` in VS Code / GitHub / any Mermaid-supporting editor (it will render live).

## Next for Grammar

(See the "Lark Grammar (Current Implementation)" section below — the parser has been fully implemented for the MVP.)

See `roadmap.md` Phase 1-4 + the Deferred Requirements list. This MVP approach lets us reach a working end-to-end (parse → generateFlowEngine) much faster.

This is a living document — amend as we go.

---

## Lark Grammar (Current Implementation)

The high-level EBNF above was turned into an **executable Lark grammar** (Earley parser for flexibility with the syntax we actually use).

The grammar is defined in the separate file `src/viva/grammars/viva.lark` (this is the canonical source of truth). `LarkParser` loads it by default, but you can also pass a custom grammar string to its constructor:

```python
from viva.parsers.lark_parser import LarkParser
p = LarkParser()  # uses grammars/viva.lark
p2 = LarkParser(grammar=my_custom_grammar)
```

### Characteristics (MVP)
- Year-only dates (`year` terminal = 1-4 digits). `plan year N` is the Nth year of the run for N from 1 to 100 (`start_year + (N-1)`). A bare `year N` below 100 is still that plan year. A bare `year N` of 100 or more is a calendar year. A birth year stays a calendar year.
- Events are flexible: time window and/or probability (in either order). Time windows support life birth/death refs (including `'s` possessive) and "N years after".
- Amounts can be followed directly by period: `150k per year`, `1k per month`, `3 million`, `2 trillion`.
- Flows support chained modifiers: `upon`/`from`/`until`/`after` life_ref.death or .birth (or 's form), compact `from year X to/until year Y`.
- `earliest of` / `latest of` pick the first or last year among events, births, deaths, and `year N`. Join members with `and`, or put commas inside parentheses. A member that does not occur is skipped. If none occur, the phrase does not occur.
- k/m/b/t + full words (thousand/million/billion/trillion, case-insensitive) scaling applied in Transformer.
- Matches current example files + new birth/relative/big-num syntax.

### Full Lark Grammar

```lark
start: program
program: declaration+
declaration: life_decl | event_decl | flow_decl

life_decl: life_kw ":" name "," life_type "," "born" year ( "," life_option )?
life_kw: LIFE | PERSON
life_type: MAN | WOMAN | PERSON | name
MAN: "man"
WOMAN: "woman"
PERSON: "person"

life_option: mortality | country | smoking
mortality: "mortality" "=" name
country: "country" "=" name
smoking: "smoking" "=" name

event_decl: "event" ":" name ( "," event_detail )+
event_detail: time_window | probability

time_window: aggregate_time
           | relative_future
           | absolute_year
           | at_age
           | after_event
           | starting_at_age
           | life_ref

relative_future: "in" "the" "next" NUMBER "years"
absolute_year: "in" year | "in" year_spec | year_spec
at_age: "at" "age" NUMBER
after_event: in_after | bare_after
in_after: "in" NUMBER "years" "after" after_target
bare_after: NUMBER "years" "after" after_target
after_target: aggregate_time | name | name "." DEATH | name "." BIRTH | name APOS_S DEATH | name APOS_S BIRTH
starting_at_age: "starting" "at" "age" NUMBER

probability: "uniform" "annual" "probability" NUMBER "%"
           | "probability" NUMBER "%" ("per" "year")?
           | "with" "probability" NUMBER "%"

flow_decl: "flow" ":" name "," flow_amount ( "," flow_modifier )*

flow_amount: absolute_amount | wealth_amount
absolute_amount: SIGNED_NUMBER UNIT? frequency?
wealth_amount: SIGNED_NUMBER "%" "of" "wealth" frequency?
flow_modifier: upon_mod | until_mod | for_mod | starting_mod | from_until_mod | from_to_mod | from_mod | after_mod | to_mod | in_year_mod | inflation_mod | rising_mod

inflation_mod: "with" "inflation"
rising_mod: "rising" SIGNED_NUMBER "%" "per" "year"

in_year_mod: "in" year | "in" year_spec | year_spec

upon_mod: "upon" upon_target
upon_target: aggregate_time | name | name "." DEATH | name "." BIRTH | name APOS_S DEATH | name APOS_S BIRTH
DEATH: "death"
BIRTH: "birth"
APOS_S: "'s"

until_mod: "until" until_target
until_target: aggregate_time | name | name "." DEATH | name "." BIRTH | name APOS_S DEATH | name APOS_S BIRTH | total_target | year_spec
total_target: NUMBER "total" | NUMBER UNIT "total"

for_mod: "for" for_target
for_target: NUMBER "years" | LIFE
LIFE: "life"

starting_mod: "starting" "at" "age" NUMBER
            | "starting" "at" person_age
person_age: name APOS_S "age" NUMBER

from_mod: "from" from_target
from_target: from_year | from_death | from_birth | aggregate_time | from_event
from_event: name
from_year: year_spec
from_death: dot_death | apos_death
from_birth: dot_birth | apos_birth
dot_death: name "." DEATH
apos_death: name APOS_S DEATH
dot_birth: name "." BIRTH
apos_birth: name APOS_S BIRTH
from_to_mod: "from" year_spec "to" year_spec
from_until_mod: "from" year_spec "until" year_spec
after_mod: "after" NUMBER "years"

to_mod: "to" year_spec

life_ref: name "." (DEATH | BIRTH) | name APOS_S (DEATH | BIRTH)

aggregate_time: "earliest" "of" time_list -> agg_earliest
              | "latest" "of" time_list -> agg_latest
time_list: and_list | paren_list
and_list: simple_time ("and" simple_time)+
paren_list: "(" simple_time paren_tail+ ")"
paren_tail: "," "and" simple_time | "," simple_time | "and" simple_time
simple_time: life_ref | year_point | name
year_point: year_spec

MONTHLY: "monthly"
YEARLY: "annually"
per_month: "per" "month"
per_year: "per" "year"
frequency: per_month | per_year | MONTHLY | YEARLY

year: YEAR
year_spec: plan_year | calendar_year
plan_year: "plan" "year" YEAR
calendar_year: "year" YEAR
?name: BARE_NAME | QUOTED_NAME | BRACKET_NAME
BARE_NAME: /[a-zA-Z0-9_][a-zA-Z0-9_]*/
QUOTED_NAME: /"(?:[\w]|[\w](?:[\w'’ -]*[\w]))"/
BRACKET_NAME: /\[(?:[\w]|[\w](?:[\w'’ -]*[\w]))\]/
YEAR: /\d{1,4}/
NUMBER: /\d+(?:[_,](?=\d)\d+)*(\.\d+(?:[_,](?=\d)\d+)*)?/
SIGNED_NUMBER: /[-+]?/ NUMBER
UNIT: /(?:thousand|million|billion|trillion|[kmbt])/i

%import common.WS
%ignore WS
COMMENT: /#[^\n]*/
%ignore COMMENT
```

(The canonical source of truth is `src/viva/grammars/viva.lark`. The full content is also shown below for reference in the docs.)

### Syntactic Trees from the Lark Grammar

The most direct way to "see the grammar in action" as a syntactic tree is to use the raw Lark parse tree:

```python
from viva import get_parse_tree

tree = get_parse_tree(open("examples/example_seminal.viva").read())
print(tree.pretty())
```

Example output (structure only; exact labels depend on how Lark represents literals/rules):

```
program
  declaration
    life_decl
      Paul
      life_typeman
      year2005
  declaration
    event_decl
      child_birth
      event_detail
        time_window
          relative_future10
      event_detail
        probability80
  declaration
    flow_decl
      child_expense
      flow_amount
        -20
        k
      flow_modifier
        upon_mod
          upon_targetchild_birth
      flow_modifier
        for_mod
          for_target20
  ...
```

This tree shows exactly how the Lark grammar tokenized and hierarchically structured your Viva source (the "syntactic tree").

- `get_parse_tree(source)` → raw `lark.Tree` (concrete syntax tree)
- `parse(source)` → high-level `Program` AST (recommended for most uses; the Transformer turns the above into nice dataclasses with scaled amounts etc.)

Both are exported at the top level: `from viva import get_parse_tree, parse`

### Visual Tree Diagram of the Lark Grammar

**Interactive Mermaid mindmap** (live version of the grammar structure):

```mermaid
mindmap
  root((Viva Lark Grammar))
    program
      start rule
      one or more declarations
    declaration
      ["life_decl, event_decl, or flow_decl"]
    Life Declarations
      life_decl
        ["life or person : name , life_type , born year"]
      life_type
        ["man, woman, person, or name"]
      year
        YEAR
    Event Declarations
      event_decl
        ["event : name , then one or more event details"]
      event_detail
        ["time_window or probability"]
      time_window
        aggregate_time
          ["earliest of, or latest of"]
          and-list, or commas inside parentheses
        relative_future
        absolute_year
        at_age
        after_event
          after_target may itself be earliest or latest
        starting_at_age
      probability
        ["uniform annual probability, probability, or with probability"]
    Flow Declarations
      flow_decl
        ["flow : name , flow_amount , then flow modifiers"]
      flow_amount
        ["SIGNED_NUMBER, optional unit, optional per period"]
        ["or SIGNED_NUMBER % of wealth, optional per period"]
      flow_modifier
        ["upon, from, until, for, or starting"]
        upon, from, and until accept earliest of and latest of
        N years after accepts earliest of and latest of
    Terminals and Lexer
      name, YEAR, NUMBER, SIGNED_NUMBER, UNIT, month, year
    Ignored
      whitespace and hash comments
    Getting Syntactic Trees
      ["get_parse_tree(source).pretty()"]
      concrete Lark tree for any viva program
```

**Editable source:** [lark-grammar-diagram.mmd](lark-grammar-diagram.mmd)

Render it at https://mermaid.live or in any Mermaid-capable editor.

(The previous `grammar-diagram.mmd` was for the pre-implementation EBNF mindmap.)

This combination (the grammar text + `get_parse_tree(...).pretty()` + the mindmap diagram) gives you a complete "syntactic tree" view of the current Lark grammar, both for the meta-grammar itself and for concrete Viva programs you write.

---

## Parser Abstraction Layer (Architecture)

To keep Viva's core independent of any specific parsing library, we use a small interface + implementation split:

### Key modules

- `viva/nodes.py` — Pure data classes (`Program`, `LifeDecl`, `EventDecl`, `FlowDecl`). Backend-agnostic.
- `viva/grammars/viva.lark` — The executable Lark grammar (the source of truth for syntax).
- `viva/parsers/base.py` — Abstract `Parser` base class + `ParseTree` protocol.
- `viva/parsers/lark_parser.py` — `LarkParser(Parser)` (the only file that imports `lark`). Accepts the grammar via its constructor.
- `viva/parser.py` — Public facade with `parse()`, `get_parse_tree()`, `generateFlowEngine()`, plus `set_default_parser()` / `get_default_parser()`.
- `viva/interpreter.py` — The simulation engine (`generateFlowEngine()` returns FlowEngine with params, param_distribs, getFlows, drawParamRealization, drawFlows).

### Using the abstract interface

```python
from viva.parsers.base import Parser
from viva.parsers.lark_parser import LarkParser
from viva.nodes import Program

p: Parser = LarkParser()
prog: Program = p.parse(viva_source)
raw_tree = p.get_parse_tree(viva_source)   # has .pretty()
```

### Swapping parsers at runtime

```python
from viva import set_default_parser
from my_custom_parser import MyPurePythonVivaParser

set_default_parser(MyPurePythonVivaParser())

# Now all calls to parse(), get_parse_tree(), and generateFlowEngine() use the new backend
engine = generateFlowEngine(source)  # returns FlowEngine
flows = engine.drawFlows(seed=42)
events = model["draw_flows"](seed=42)
```

You can also inspect or restore the current default:

```python
from viva import get_default_parser
current = get_default_parser()
```

This design (combined with the grammar living in `grammars/viva.lark` and being injectable into `LarkParser`) makes it straightforward to replace Lark in the future with a minimal custom implementation (removing the runtime dependency on Lark while keeping the public API and simulation logic unchanged).

### Public exports (from `viva`)

- `parse(source)` / `get_parse_tree(source)` / `generateFlowEngine(...)`
- `set_default_parser(parser)`, `get_default_parser()`
- `Parser`, `ParseTree`, `LarkParser` (for type hints and advanced use)
- The AST classes: `Program`, `LifeDecl`, `EventDecl`, `FlowDecl`
- `FlowEngine` (returned by generateFlowEngine)

`generateFlowEngine` returns a FlowEngine with:
.params, .param_distribs, .getFlows, .drawParamRealization, .drawFlows
(for MC/stats and controlled flow generation).

All Lark-specific details are encapsulated. The rest of the Viva codebase (including `simulate`) only talks to the `Parser` interface.