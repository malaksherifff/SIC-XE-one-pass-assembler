# SIC/XE One-Pass Assembler
## Team: Mohamed Mazen Elagamy - Lojan Essam Farouk - Malak Sherif
A one-pass assembler for a **modified SIC/XE** machine, written in Python (MVC layout, `unittest` tests).
It follows the course project PDF (`docs/Project_ONE_PASS.pdf`), which is the source of truth.

> **Status:** the front half is done and tested (instruction table, parser, sizing,
> address counter, rearranger R1, symbol and literal tables). The encoder, forward-reference
> corrections (R4), object records and mask (R6),# SIC/XE One-Pass Assembler

A one-pass assembler for a modified SIC/XE machine, written in Python. It reads an assembly source file, moves variable definitions to the top of the program to remove as many forward references as possible, and then assembles the result in a single pass. The outputs are an object program (H, T and E records), a trace file and the rearranged source.

The rules implemented here come from the course specification, `docs/Project_ONE_PASS.pdf`. Where this README and the PDF disagree, the PDF is correct.

## Status

Implemented and tested:

- instruction table, parser, statement sizing, address counter
- source rearranger (R1)
- symbol table and literal table with forward-reference lists (R2)
- operand reader and encoder for all six formats and the data directives (R3)
- object record writer, including the relocation mask (R6)

Still in progress: the main loop that connects these parts (forward-reference corrections, literal corrections, error reporting), the trace file, the output files and the GUI. Until the main loop is finished, `main.py` does not assemble a file from the command line.

## Requirements

Python 3.10 or newer. There are no third-party dependencies and nothing to build. Run every command from the project root. On macOS and Linux use `python3` in place of `py`.

## Usage

| Task | Command |
| --- | --- |
| Run all tests | `py -m unittest discover -v` |
| Run one test file | `py -m unittest tests.test_encoder -v` |
| Print the address of every line in a source file | `py -m tests.show_locctr input\TEST_REARRANGE.txt` |

`pytest` also works if it is installed (`py -m pytest`), but it is not required.

## The target machine

| Format | Size | Written as | Notes |
| --- | --- | --- | --- |
| 1 | 1 byte | `FIX` | Opcode only |
| 2 | 2 bytes | `ADDR A,S` | Register operands |
| 3 | 3 bytes | `LDA BUF` | Labels are PC-relative, displacement -2048 to 2047. No base register |
| 4 | 4 bytes | `+LDA BUF` | 20-bit address, e = 1 |
| 5 | 3 bytes | `ADDK X,5` | ADDK is F8, SUBK is F9. Registers A, X, L, B, S, T. Constant 0 to 255 |
| 6 | 3 bytes | `&LDA BUF` | 16-bit direct address. `,X`, `#` and `@` are errors |

Directives: `START`, `END`, `LTORG`, `RESW`, `RESB`, `WORD`, `BYTE`. Literals are written `=C'...'` or `=X'...'`; identical text is one table entry, and the pool is placed at each `LTORG` and at `END`. `START` takes a hexadecimal value. `RESW`, `RESB`, `WORD` and `#n` take decimal values.

The instruction set is the standard SIC/XE table without `SIO`, `HIO` and `TIO`, plus `ADDK` and `SUBK`. Not supported: SIC compatibility (n = i = 0 is how format 6 is recognised), `BASE`, `NOBASE`, `EQU`, `ORG`, `USE`, `CSECT` and expressions in operands.

## How it works

1. **Parse.** `parser.py` splits each line into label, mnemonic, operand and comment.
2. **Rearrange (R1).** Labeled `RESW`, `RESB`, `BYTE` and `WORD` (with a decimal constant) are moved to just after `START`, keeping their order. A variable stays in place if moving it would push a format 3 reference that was in range out of range. A `WORD` whose operand is a label is never moved. The result includes a report that says, for each variable, whether it moved and, if not, which instruction prevented it.
3. **Assemble in one pass.** For each statement the assembler computes its size, advances LOCCTR, encodes it, updates the symbol and literal tables and adds the code to the open T record.

**Forward references.** When an instruction uses a name that is not defined yet, the encoder writes dummy zeros in the address field and the assembler adds the instruction's address and statement to that name's reference list. When the label is reached, the assembler flushes the open T record, encodes each listed instruction again at its original address, and writes each result as a correction T record, in list order. Literals work the same way: the first use is a forward reference, and the corrections are written after the pool is placed.

**Relocation mask.** The mask has three hex digits and counts half-bytes from the end of the T record. A record is cut immediately after any item that holds a final address.

| Item | Mask |
| --- | --- |
| Format 4 with a final address | `01F` |
| Format 6 with a final address | `00F` |
| `WORD` holding a final address | `03F` |
| Everything else, including format 3 corrections and items written with dummy zeros | `000` |

A T record holds at most 30 bytes. A gap in addresses (after `RESW` or `RESB`) starts a new record.

**Errors.** A statement with an error produces no code, but LOCCTR still advances by the size the statement would have had, so later addresses are unaffected. Errors are reported with the line number in the trace and on the console.

## Project layout

```
main.py             entry point
controller/         connects the model to the user interface
model/
  optab.py          instruction table, register table, directives
  parser.py         source line -> Statement
  sizing.py         size in bytes of a statement
  locctr.py         preliminary address pass (used by the rearranger)
  rearranger.py     R1: moves variables after START
  tables.py         R2: symbol table and literal table
  literals.py       R5: literal pool placement
  operands.py       splits #, @, ,X, literals, numbers and labels
  encoder.py        R3: Statement -> object code
  records.py        R6: H, T and E records and the mask
  assembler.py      main loop
  trace.py          R7: trace output
view/gui.py         graphical interface (bonus)
input/              test programs
tests/              unit tests and golden files
docs/               course specification
output/             generated files
```

## Modules

**`encoder.py`** exposes `encode(statement, address, symtab, littab)`, which returns an `EncodeResult(code, error, relocatable, undefined)`. `code` is empty when there is an error. `relocatable` is true only for a format 4, format 6 or `WORD` item that holds a final address. `undefined` is the name of the label or literal that is not known yet. The encoder only reads the tables, so encoding the same statement again later is safe; the main loop is responsible for recording references.

**`tables.py`** keeps one `Symbol` per name and one `LiteralEntry` per distinct literal, each with a list of pending references (oldest first). `SymbolTable.use(name, address, statement)` returns the address, or `None` and a recorded reference if the name is not defined. `SymbolTable.define(name, address)` returns the references to correct, or `None` for a duplicate label. `LiteralTable.use` behaves the same way.

**`rearranger.py`** tries each variable in original order, computes addresses for the trial layout with `compute_locctr`, and re-checks every format 3 instruction that was in range. It re-checks variables accepted earlier as well, because moving one variable can break a reference to another. `rearrange(statements)` returns the new statement order and a report; `rearranged_text` writes the new source.

**`sizing.py`** returns `(size, error)` for a statement. On an error it still returns the size the statement would have had.

**`locctr.py`** assigns an address to every statement. It is a preliminary pass for the rearranger; the assembler keeps its own LOCCTR in the main loop.

## Testing

Each module has its own test file in `tests/`. `test_rearranger_big` runs the rearranger on `input/TEST_REARRANGE.txt` and checks which variables move and why, including the rule that a format 3 instruction that was in range before the move is still in range afterwards.

`tests/cases/` holds `TESTFW.txt` and `TESTFW_expected_obj.txt`, the reference object program for the course test file. Encoder tests use values taken from it.

`input/TEST_CUSTOM.txt` is a general program with forward references, literals, `LTORG` and all formats. `input/TEST_REARRANGE.txt` has many late variable definitions, three that must stay in place, and one example of each address-pass error.

## Assumptions

These are points the specification leaves open. Each is a single decision in the code and is easy to change.

- A T record is cut when a label is defined (before its corrections), not when a forward reference is used. The reference object program for `TESTFW` follows this.
- An immediate constant in a format 3 instruction uses the same range as a displacement (-2048 to 2047).
- `&RSUB` encodes as `4C 00 00`.
- A labeled data line with a bad operand still counts as a variable and is moved.
- `WORD 3,4,70` (a list) is not a variable and is a bad operand.
- Source fields are separated by whitespace.

## Output files

For `TESTFW.txt` the assembler writes `TESTFW_student_obj.txt`, `TESTFW_student_trace.txt` and `TESTFW_student_rearranged.txt` to `output/`.

## Team

Malak Sherif, Mohamed Elagamy and Lojan. trace (R7), full error reporting (R8) and the
> main loop are still open, so `main.py` does not assemble a file yet. See the checklist at the end.

## How to run

Requires Python 3.10 or newer (developed on 3.14). There is nothing to install or build.
All commands are run from the project's main folder.

| What | Command |
| --- | --- |
| Run all tests | `py -m unittest discover -v` |
| Run one test file | `py -m unittest tests.test_rearranger -v` |
| Print the address of every line of a source file | `py -m tests.show_locctr` (uses `input/TEST_CUSTOM.txt`) or `py -m tests.show_locctr input\TEST_REARRANGE.txt` |
| Assemble a file | not available yet (`main.py` is empty) |

On macOS or Linux use `python3` instead of `py`.

## The machine in one page

- **Formats:** 1 (1 byte), 2 (2 bytes), 3 (3 bytes, PC-relative only, displacement -2048 to 2047),
  4 (`+`, 4 bytes), 5 (`ADDK`/`SUBK`, 3 bytes, no prefix) and 6 (`&`, 3 bytes, 16-bit address).
- **Not supported:** SIC compatibility (n = i = 0 is how format 6 is recognized), BASE, NOBASE, EQU, ORG, USE, CSECT, expressions.
- **Directives:** `START`, `END`, `LTORG`, `RESW`, `RESB`, `WORD`, `BYTE`.
- **Literals:** `=C'...'` and `=X'...'`, one table entry per distinct text, pool placed at `LTORG` and `END`.
- **Numbers:** `START` is hex; `RESW`, `RESB`, `WORD` and `#n` are decimal.

## Project layout

```
main.py               entry point (empty for now)
controller/           connects the model to the user (empty for now)
model/                the assembler itself
  optab.py            instruction table
  parser.py           source line -> fields
  sizing.py           how many bytes a statement takes
  locctr.py           address of every line + symbol table (preliminary pass)
  rearranger.py       R1: moves variables to the top
  tables.py           R2: SYMTAB and literal table
  literals.py         R5: literal pool placement
  encoder.py, forward_refs.py, records.py, trace.py, errors.py, assembler.py   (empty, open items)
view/gui.py           bonus GUI (empty)
input/                test programs
tests/                unit tests, one file per module
docs/                 the project PDF
output/               generated files go here
```

## How the finished assembler will flow

```
source file
   -> parser            (lines -> Statement objects)
   -> rearranger  R1    (variables moved after START; report of what moved or why not)
   -> main loop, ONE pass over the rearranged source:
        sizing + LOCCTR, symbol table, encoder, forward references, literals,
        object records, trace
   -> TESTFW_student_obj.txt, _trace.txt, _rearranged.txt
```

Today the code covers the first two steps and the building blocks (sizing, tables) of the third.

## Module guide

### `model/optab.py`
- `Instruction(opcode, format, size)`: one row of the table (a frozen dataclass).
- `OPTAB`: every mnemonic. Formats 1, 2, 3 and 5 are written out by hand; a loop then adds `+MNEMONIC`
  (format 4, 4 bytes) and `&MNEMONIC` (format 6, 3 bytes) for every format 3 instruction.
  137 entries. SIO, HIO and TIO are not included; `ADDK` (F8) and `SUBK` (F9) are.
- `REGTAB`: register numbers (A=0, X=1, L=2, B=3, S=4, T=5, F=6, PC=8, SW=9).
- `DIRECTIVES`: the seven supported directives.

### `model/parser.py`
Cuts lines into pieces. It does not check that the instruction exists or that the operand makes sense.
- `Statement`: `line_number`, `label`, `mnemonic`, `operand`, `raw_line`, `comment`.
- `parse_line(line_number, raw_line)`: returns a `Statement`, or `None` for blank lines and lines starting with `.`.
  A line that starts with whitespace has no label. The mnemonic is upper-cased (`+` and `&` are kept).
  Spaces inside quotes belong to the field (`C'HELLO WORLD'`). Instructions that never take an operand
  (`RSUB`, `FIX`, `FLOAT`, `NORM`, `LTORG`) treat anything after them as a comment.
- `parse_source(text)` and `parse_file(path)`: whole programs.
- **Assumption:** fields are separated by whitespace. If the real TESTFW layout differs, change `parse_line`.

### `model/sizing.py`
Returns `(size, error_message_or_None)`. On an error it still returns the size the statement would have had,
so later addresses stay correct (R8).
- `constant_size("C'EOF'")` is 3, `constant_size("X'F1'")` is 1. Errors: odd number of hex digits, bad hex digit, empty or malformed constant.
- `constant_bytes(text)`: the actual bytes (`C'EOF'` -> `45 4F 46`).
- `literal_size("=C'EOF'")`: same, with the `=` removed.
- `statement_size(statement)`: `START`/`END`/`LTORG` = 0, `WORD` = 3, `RESW n` = 3n, `RESB n` = n, `BYTE` by its constant,
  instructions by `OPTAB`. A `+` or `&` on a format 1, 2 or 5 instruction is an error but keeps the base size.
  An unknown instruction has size 0 and an error.

### `model/locctr.py`
A **preliminary pass** that gives every statement an address. The rearranger uses it to try layouts.
The real assembler will keep its own LOCCTR inside the main loop.
- `compute_locctr(statements)` returns a `LocctrResult` with: `program_name`, `start_address`, `program_length`,
  `lines` (each a `Line` with `statement`, `address`, `size`, `error`), `symbols` (label -> address),
  `literals` (placed in pool order), and `errors` (strings with line numbers).
- Rules: `START` is hex and must be the first statement; a duplicate label keeps its first address;
  a literal gets its address at the next `LTORG` or at `END` (first use order, identical text stored once);
  statements after `END` are ignored; a missing `END` is an error; empty input does not crash.
- Program length = final LOCCTR minus the start address (it includes the literal pools).

### `model/rearranger.py` (R1)
Moves variable definitions to just after `START`, so that as many forward references as possible disappear.
- A **variable** is a labeled `RESW`, `RESB`, `BYTE`, or `WORD` with a decimal constant.
- A `WORD` whose operand is a label (like `PTR WORD BUFFER`) is **never** moved, and neither is unlabeled data.
- `START` stays first, `END` stays last, instructions and `LTORG` keep their order.
- A variable stays if moving it (together with the variables already accepted) would push a format 3 instruction
  that was in range (-2048 to 2047) out of range. Formats 4 and 6 never block a move.
- How it works: it keeps a watch list of format 3 instructions that were in range. For each variable, in original order,
  it builds a trial layout, computes addresses with `compute_locctr`, and checks the whole list again. Re-checking
  earlier accepted moves matters: moving a second variable can break a reference to the first.
- `rearrange(statements)` returns `RearrangeResult(statements, report)`; each `MoveReport` has `label`,
  `line_number`, `moved` and `reason` (for example `line 45 (LDA NEAR) would go out of range of NEAR`).
- `rearranged_text(statements)` writes the new order using each statement's original line. Comment lines are dropped.

### `model/tables.py` (R2)
- `SymbolTable` (SYMTAB): `use(name)` returns the address, or adds the name as undefined and returns `None`;
  `define(name, address)` returns `False` for a duplicate; `undefined_names()` for the error at END; `rows()` for the trace.
- `LiteralTable`: `use(text)` makes one entry per distinct text; `place_pool(locctr)` gives addresses in first-use order.
  Each `LiteralEntry` has `text`, `length`, `address`, `placed`, `error` and `data()` (the pool bytes).
- **Forward-reference lists are not here yet.** They come with R4 (see the handoff notes below).

### `model/literals.py` (R5)
- `is_literal(operand)`: true for an operand starting with `=`.
- `place_pool(table, locctr)`: places every waiting literal and returns the pool items (address and bytes) and the new LOCCTR.
  A bad literal gets no bytes but still takes its space. The corrections after the pool are not written yet (they need R4).

## Tests

`py -m unittest discover -v` runs everything. One test file per module:
`test_optab`, `test_parser`, `test_sizing`, `test_locctr`, `test_rearranger`, `test_rearranger_big`, `test_tables`, `test_literals`.
`test_rearranger_big` runs the rearranger on `input/TEST_REARRANGE.txt` and checks which variables moved, which stayed and why.
It also checks the key safety rule: every format 3 instruction that was in range before is still in range afterwards.

Test programs in `input/`:
- `TEST_CUSTOM.txt`: a general program with forward references, literals, LTORG and all formats.
- `TEST_REARRANGE.txt`: many variables defined late, three that must stay, and one example of each address-pass error.
  Section 3 holds lines that only the encoder will report (format 5 and 6 errors, undefined symbol, format 3 out of range).

## Open work and handoff notes

Order of work: encoder, then R4, R6, R7, R8, the main loop, the output files, the report, and the GUI.

1. **Forward-reference lists (R4).** Add a list of references (instruction address plus statement, oldest first) to `Symbol`
   and `LiteralEntry`; let `use` take the address and statement; let `define` return the references to correct. Update `test_tables.py` and `test_literals.py`.
2. **Literal corrections (R5).** Extend `place_pool` in `literals.py` to return the corrections: literal by literal in pool order, each in reference order.
3. **Encoder (R3).** Needs three hooks: dummy zeros plus the undefined symbol's name; re-encode a whole instruction at its original address;
   a relocatable flag (format 4, format 6 and WORD with a final address).
4. **Mask and cutting (R6).** `01F` final format 4 address, `00F` final format 6 address, `03F` WORD with a final address, `000` for everything else
   (format 3 corrections and dummy-zero items included). 30-byte maximum per T record; cut right after any relocatable item.
5. **Main loop.** At a label: define it, flush the open T record, write the corrections in list order, then assemble the labeled statement.
   At `LTORG` and `END`: place the pool, write its bytes, flush, write the literal corrections. At `END`: undefined symbols are errors;
   entry point = the `END` operand's address (or the first instruction); program length = final LOCCTR minus the start address.
6. **Errors (R8).** A statement with an error produces no code, but LOCCTR advances by the size it would have had.

## Assumptions to confirm

- T records are cut when a symbol is resolved (before its corrections), not at the forward-reference use.
- A labeled data line with a bad operand still counts as a variable and is moved.
- `WORD 3,4,70` (a list) is not a variable and is a bad operand for the encoder.
- The real TESTFW layout is unknown; the parser assumes whitespace-separated fields.

## Deliverables (from the PDF)

Source code with this README; `TESTFW_student_obj.txt`; `TESTFW_student_trace.txt`; `TESTFW_student_rearranged.txt`; a report.
Bonus: a GUI instead of the trace file, and early delivery by 8 December 2026.
