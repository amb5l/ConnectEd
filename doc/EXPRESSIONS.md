# Expressions

Expressions must be supported for both parameters and state transitions. Given ConnectEd's ambition to support HDL-agnostic design, we need a portable expression syntax. Its definition is provided below. VHDL and Verilog syntax are supported beside it, for designers who prefer to write in the language they know.

Status: proposal, 6 December 2026. Items marked *later* are reserved in the syntax but not in the first implementation. Open points are collected in [Open questions](#open-questions).

## Principles

- **Three syntaxes, one meaning.** An expression is written in **ConnectEd** syntax (the portable syntax defined here), in **VHDL** syntax or in **Verilog** syntax. All three are read into the same expression tree, and VHDL or Verilog is printed from that tree.
- **ConnectEd syntax is always portable.** Anything it accepts can be printed in both languages. It is the default.
- **VHDL and Verilog syntax are portable where they can be.** An expression in one of them that ConnectEd can read and check is printed in the other language too. One that it cannot is still accepted, and is used as written in its own language only.
- **Familiar spelling.** ConnectEd syntax uses the C-style operators that Verilog, SystemVerilog and C share. Parameter expressions in existing diagrams (`WIDTH-1`, `(1 << LOG2_DEPTH) - 1`) are already written this way and stay valid.
- **Typed.** Every name has a type, and a portable expression is checked before anything is generated. The two HDLs disagree about types more than about spelling, so the checker is what makes an expression portable.
- **Refuse rather than guess.** Where VHDL and Verilog would give different results (width extension, mixed signedness, operator precedence traps), an expression is not portable until the author makes the intent explicit.

## Syntaxes

Every expression has a syntax: **ConnectEd**, **VHDL** or **Verilog**. It is stored with the expression and never guessed from the text (`&` is concatenation in VHDL and bitwise AND in Verilog and ConnectEd).

Where the syntax is chosen:

| Expression | Syntax set by |
|---|---|
| Parameter value | the parameter's own Syntax column ([PARAMETERS.md](PARAMETERS.md)) |
| Transition condition, action right-hand side, default and reset value | the diagram's Expression Syntax property ([FSM.md](FSM.md)) |
| Vector bounds inside a name (`count[WIDTH-1:0]`) | always ConnectEd: the brackets are ConnectEd's own notation and there is nowhere to record a choice |

What happens to an expression when HDL is generated:

| Written in | Generating VHDL | Generating Verilog |
|---|---|---|
| ConnectEd | printed from the tree | printed from the tree |
| VHDL, portable | the author's text, unchanged | printed from the tree |
| VHDL, native-only | the author's text, unchanged | error naming the expression |
| Verilog, portable | printed from the tree | the author's text, unchanged |
| Verilog, native-only | error naming the expression | the author's text, unchanged |

- A VHDL or Verilog expression is **portable** when it uses only the constructs in the table below and passes the same type rules as ConnectEd syntax ([Strictness](#strictness)). Otherwise it is **native-only**: a function call from a package, an attribute, a custom type, or simply operands of unequal width.
- Native-only is not an error in itself. It marks the expression in the editor and blocks generation of the other language only. A diagram option, **Require Portable Expressions**, turns it into an error for designs that must generate both.
- ConnectEd can evaluate a constant expression (for example to compare two vector widths) only if it is portable. The value of a native-only parameter is unknown to ConnectEd, as every parameter's value is today.
- **Convert Expression Syntax** rewrites portable expressions from any syntax into any other, and lists those it could not convert.

The portable constructs, in each syntax:

| Construct | ConnectEd | VHDL | Verilog |
|---|---|---|---|
| name, index, slice | `a`, `a[3]`, `a[7:4]` | `a`, `a(3)`, `a(7 downto 4)` | `a`, `a[3]`, `a[7:4]` |
| bit literal | `0`, `1` | `'0'`, `'1'` | `1'b0`, `1'b1`; `0`, `1` where a bit is expected |
| vector literal | `0b1010`, `0xFF` | `"1010"`, `x"FF"` | `4'b1010`, `8'hFF` |
| integer literal | `42` | `42` | `42`, `8'd42` |
| equality | `==`  `!=` | `=`  `/=` | `==`  `!=` |
| ordering | `<`  `<=`  `>`  `>=` | the same | the same |
| logical | `!`  `&&`  `\|\|` | `not`  `and`  `or` on booleans | `!`  `&&`  `\|\|` |
| bitwise | `~`  `&`  `\|`  `^` | `not`  `and`  `or`  `xor` on bits and vectors | `~`  `&`  `\|`  `^` |
| arithmetic | `+`  `-`  `*`  `/`  `%`  `**` | `+`  `-`  `*`  `/`  `rem`  `**` | `+`  `-`  `*`  `/`  `%`  `**` |
| shift | `<<`  `>>` | `shift_left`, `shift_right` | `<<`  `>>`  `>>>` |
| concatenation | `{a, b}` | `a & b` | `{a, b}` |
| conversion | `unsigned(x)`, `signed(x)`, `vector(x)`, `resize(x, n)` | `unsigned(x)`, `signed(x)`, `std_logic_vector(x)`, `resize(x, n)` | `$unsigned(x)`, `$signed(x)` |
| `clog2` | `clog2(n)` | none portable | `$clog2(n)` |

Each native syntax is read with its own language's precedence and its own literal rules: a Verilog `8'hFF` carries its width, and a VHDL `x"FF"` is eight bits. The parenthesis rules under [Strictness](#strictness) apply to ConnectEd syntax only.

**The rest of this document defines ConnectEd syntax.** Its types and type rules are also the ones a VHDL or Verilog expression must satisfy to be portable.

## Where expressions appear

| Context | Examples | Result must be |
|---|---|---|
| **Constant**: parameter defaults, vector bounds | `868`, `WIDTH-1`, `(1 << LOG2_DEPTH) - 1` | `integer`; may use literals and parameters only |
| **Condition**: on a state transition | `start`, `count == CLKS_PER_BIT - 1`, `!busy && ready` | `boolean` (a `bit` is accepted, see below) |
| **Value**: the right-hand side of an action; default and reset values | `0`, `count + 1`, `{flags[2:0], carry}` | the type of the target |

A constant expression can be evaluated by ConnectEd whenever every parameter it uses has a value. The others are only checked and printed.

## Types

| Type | Meaning | VHDL | Verilog |
|---|---|---|---|
| `bit` | one bit | `std_logic` | 1-bit net or `reg` |
| `vector[m:l]` | bits with no numeric meaning | `std_logic_vector(m downto l)` | `[m:l]` |
| `unsigned[m:l]` | unsigned number | `numeric_std.unsigned` | `[m:l]` |
| `signed[m:l]` | two's complement number | `numeric_std.signed` | `signed [m:l]` |
| `integer` | parameters and constant expressions | `integer` | `integer`, or an untyped `parameter` |
| `boolean` | the result of a comparison or logical operator | `boolean` | 1-bit value |

`boolean` exists only inside expressions; nothing is declared with it. Bounds `m` and `l` are constant expressions.

## Names

- A name refers to a port, signal or parameter of the diagram.
- A name starts with a letter, continues with letters, digits and single underscores, and does not end with an underscore. This is the set legal in both languages. Reserved words of either language are refused, as are `true` and `false`.
- Names are matched exactly, but must be unique ignoring case, since VHDL does not distinguish case.
- **Index:** `a[3]` gives a `bit`. The index may be a constant expression or an `unsigned` value.
- **Slice:** `a[7:4]` gives the same kind of type as `a`, four bits wide. Bounds are constant expressions and run in the same direction as the declaration.

## Literals

| Form | Examples | Notes |
|---|---|---|
| Decimal | `0`, `42`, `1_000` | |
| Hexadecimal | `0xFF`, `0x00_1F` | |
| Binary | `0b1010`, `0b1010_0101` | |
| Boolean | `true`, `false` | |

Underscores may separate digits. Letters in a literal may be either case. There are no negative literals: `-1` is unary minus applied to `1`.

**A literal has no type of its own; it takes the type its context requires.**

- Next to an operand, or assigned to a target, of type `bit`, `vector`, `unsigned` or `signed`, the literal becomes that type and width. It is an error if the value does not fit: `count == 256` is refused for an 8-bit `count`, and only `0` and `1` are accepted for a `bit`.
- In an `integer` context it is an integer.
- Where the context fixes no width (an operand of a concatenation), a binary or hexadecimal literal takes its width from its digits, leading zeros included: `0b0011` is four bits and `0x0F` is eight. A decimal literal is an error there.

This is why there are no sized literals such as Verilog's `8'hFF`: the width always comes from the declaration of whatever the literal meets.

Not supported: unknown and high-impedance values (`X`, `Z`, `-`), real numbers, strings, and character literals.

## Operators

| Group | Operators | Operands | Result |
|---|---|---|---|
| Unary | `-`  `~`  `!` | see below | |
| Power | `**` | `integer` | `integer` |
| Multiplicative | `*`  `/`  `%` | `integer` | `integer` |
| Additive | `+`  `-` | `integer`, `unsigned`, `signed` | same as operands |
| Shift | `<<`  `>>` | left: `integer`, `vector`, `unsigned`, `signed`; right: constant | same as left |
| Relational | `<`  `<=`  `>`  `>=` | `integer`, `unsigned`, `signed` | `boolean` |
| Equality | `==`  `!=` | any, both the same | `boolean` |
| Bitwise | `&`  `^`  `\|` | `bit`, `vector`, `unsigned`, `signed`, `integer` | same as operands |
| Logical | `&&`  `\|\|` | `boolean` | `boolean` |
| Concatenation | `{a, b, ...}` | `bit`, `vector`, `unsigned`, `signed` | wider value of the first operand's kind |
| Grouping | `( )` | | |

The table is in order of precedence, tightest first; binary operators associate left to right.

- **Unary.** `-` negates an `integer` or `signed`. `~` inverts each bit of a `bit`, `vector`, `unsigned` or `signed`. `!` negates a `boolean`.
- **Arithmetic wraps.** `+` and `-` on `unsigned` or `signed` give a result of the operands' width; the carry is lost. To keep it, widen an operand first with `resize`.
- **Division truncates toward zero** and `%` takes the sign of the left operand, as in both HDLs (VHDL `rem`). So `-7 / 2` is `-3` and `-7 % 2` is `-1`.
- **Shifts.** `>>` fills with zeros on `vector` and `unsigned`, and with the sign bit on `signed`. On integers, `a << n` means `a * 2**n` and `a >> n` means `a / 2**n`; `a` must not be negative.
- **`*`, `/`, `%` and `**` are integer-only** for now, which covers parameters. Multiplication of `unsigned` and `signed` values is *later*.
- **Bitwise operators on integers** are evaluated by ConnectEd when the operands are constants. VHDL has no bitwise operators on `integer`, so an expression such as `MASK & FLAGS` over two parameters cannot be printed as VHDL and is refused.

### Strictness

These rules are what keep the two generated languages equivalent.

- **Widths must match.** Both operands of a binary operator have the same width, and a value has the width of its target. Nothing is extended or truncated implicitly.
- **Signedness is not mixed.** `unsigned` with `signed` is an error; convert one explicitly.
- **No arithmetic on `vector`.** Declare the signal `unsigned` or `signed`, or convert it.
- **Integers meet numbers freely.** An `integer` operand (a parameter, or a constant expression) next to an `unsigned` or `signed` operand is converted to that type and width, as a literal is: `timer == CLKS_PER_BIT - 1`.
- **A `bit` is accepted as a condition** and as an operand of `!`, `&&` and `||`, where it means `== 1`. So `start && !busy` is valid. A `vector` or number is not accepted; write `count != 0`.
- **Some combinations need parentheses.** Languages disagree about how tightly these bind, so they are errors without parentheses:
  - a bitwise operator next to an equality or relational operator: write `(a & b) == c`;
  - different bitwise operators together: write `(a & b) | c`;
  - `&&` next to `||`: write `(a && b) || c`;
  - unary minus on the left operand of `**`: write `(-a) ** b` or `-(a ** b)`.

## Functions

| Function | Meaning | Status |
|---|---|---|
| `unsigned(x)`, `signed(x)`, `vector(x)` | reinterpret the same bits as another type | first implementation |
| `resize(x, n)` | `x` extended or truncated to `n` bits: `unsigned` and `vector` zero-extend, `signed` sign-extends | first implementation |
| `clog2(n)` | bits needed to count `n` things; `integer` to `integer` | first implementation |
| `min(a, b)`, `max(a, b)` | on integers | *later* |
| `c ? a : b` | conditional value | *later* |
| `{n{a}}` | replication | *later* |
| reduction (`and`, `or`, `xor` of all bits) | | *later* |

There are no user-defined functions and no calls into the HDL in ConnectEd syntax. An expression that needs one is written in VHDL or Verilog syntax and is native-only.

## How expressions are printed

This is how a ConnectEd expression is printed in each language, and how a portable VHDL or Verilog expression is printed in the other one.

| Written | VHDL | Verilog |
|---|---|---|
| `start` (condition, `bit`) | `start = '1'` | `start` |
| `start && !busy` | `start = '1' and not (busy = '1')` | `start && !busy` |
| `busy == 0` | `busy = '0'` | `busy == 1'b0` |
| `count == 0` (`unsigned[7:0]`) | `count = 0` | `count == 8'd0` |
| `mode == 0b10` (`vector[1:0]`) | `mode = "10"` | `mode == 2'b10` |
| `count + 1` | `count + 1` | `count + 8'd1` |
| `timer == CLKS_PER_BIT - 1` | `timer = CLKS_PER_BIT - 1` | `timer == CLKS_PER_BIT - 1` |
| `a & b` (vectors) | `a and b` | `a & b` |
| `~mask` | `not mask` | `~mask` |
| `data[7:4]` | `data(7 downto 4)` | `data[7:4]` |
| `{flags[2:0], carry}` | `flags(2 downto 0) & carry` | `{flags[2:0], carry}` |
| `x << 2` (`unsigned`) | `shift_left(x, 2)` | `x << 2` |
| `(1 << LOG2_DEPTH) - 1` (constant) | `2**LOG2_DEPTH - 1` | `(1 << LOG2_DEPTH) - 1` |
| `resize(count, 16)` | `resize(count, 16)` | `{8'd0, count}` |
| `clog2(DEPTH)` | `integer(ceil(log2(real(DEPTH))))` | `$clog2(DEPTH)` |
| value `0` for `vector[7:0]` | `(others => '0')` | `8'd0` |

Printing adds whatever parentheses the target language needs; the author's own parentheses are not preserved.

## Grammar

```
expression   = logical-or ;
logical-or   = logical-and { "||" logical-and } ;
logical-and  = bit-or      { "&&" bit-or } ;
bit-or       = bit-xor     { "|"  bit-xor } ;
bit-xor      = bit-and     { "^"  bit-and } ;
bit-and      = equality    { "&"  equality } ;
equality     = relational  { ( "==" | "!=" ) relational } ;
relational   = shift       { ( "<" | "<=" | ">" | ">=" ) shift } ;
shift        = additive    { ( "<<" | ">>" ) additive } ;
additive     = term        { ( "+" | "-" ) term } ;
term         = power       { ( "*" | "/" | "%" ) power } ;
power        = unary       { "**" unary } ;
unary        = ( "-" | "~" | "!" ) unary | primary ;
primary      = literal
             | name [ "[" expression [ ":" expression ] "]" ]
             | name "(" expression { "," expression } ")"
             | "{" expression { "," expression } "}"
             | "(" expression ")" ;
literal      = decimal | "0x" hex-digits | "0b" binary-digits | "true" | "false" ;
```

The combinations listed under [Strictness](#strictness) parse under this grammar and are then rejected by the checker, so that the error message can say what to parenthesise. White space is free between tokens. There are no comments.

## Implementation notes

- **Package.** A Qt-free package, `hdl/expr/`: one tree (`ast.py`), a type checker (`types.py`), a constant evaluator, and per syntax a lexer and a small hand-written precedence parser (`connected.py`, `vhdl.py`, `verilog.py`). The VHDL and Verilog modules also hold the printers; a ConnectEd printer is needed only for Convert Expression Syntax.
- **Staging.** (1) ConnectEd parser, checker, evaluator and both printers: everything portable works. (2) VHDL and Verilog accepted as text and used unchanged in their own language, which needs only their lexers (to find the names an expression uses). (3) VHDL and Verilog parsers, which make those expressions portable where they can be.
- **The existing evaluator.** `core/expr.py` (`SafeExpressionEvaluator`) evaluates vector bounds today by walking Python's own `ast`. It cannot parse `!`, `&&` or `{a, b}`, so it is replaced by the evaluator above, keeping the `evaluate(expr, variables)` entry point that `netlist.py` uses. Three behaviours change:
  - `/` and `%` follow the HDLs (truncate toward zero) instead of Python (floor). Results differ only for negative operands.
  - `-a ** b` now needs parentheses. Python reads it as `-(a ** b)` and Verilog as `(-a) ** b`.
  - Floating-point values are no longer accepted.
- **Parameters.** `netlist.py` currently evaluates bounds with no parameter values (`_rangeDelta`: "uses a parameter, whose value is not known here"). Once parameters exist as items ([PARAMETERS.md](PARAMETERS.md)), their defaults are the `variables` for evaluation.
- **Errors** carry the position within the expression, so the editor can mark the offending token.

## Open questions

- **E1.** *Settled:* [FSM.md](FSM.md) draft 10 adopts this document. Its `Expression Syntax` property offers ConnectEd (default), VHDL and Verilog.
- **E2.** *Settled:* a parameter chooses its syntax per row; conditions and actions in state machines use one syntax per diagram, so that a sheet reads in one notation.
- **E3. Unknown and high-impedance values.** Tri-state outputs need `Z`. Not supported above. A `Z` literal valid only as a value for an output is the obvious extension.
- **E4. Dynamic index.** `a[i]` with a signal as index is allowed above. Dynamic slices are not.
- **E5. `clog2` in VHDL** needs `ieee.math_real`, which synthesis tools accept for constants. The alternative is for ConnectEd to emit a small function into the architecture.
- **E6. Assignment targets.** An action is `target = expression`. The target (a name, optionally indexed or sliced) is written in the same syntax as the expression; whether actions are specified here or stay in FSM.md is to be decided.
