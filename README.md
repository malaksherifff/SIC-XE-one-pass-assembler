# SIC/XE One-Pass Assembler

A one-pass assembler for a **modified SIC/XE** machine, written in Python (MVC layout, `unittest` tests).
It follows the course project PDF (`docs/Project_ONE_PASS.pdf`), which is the source of truth.

> **Status (3 Dec 2026):** the front half is done and tested (instruction table, parser, sizing,
> address counter, rearranger R1, symbol and literal tables). The encoder, forward-reference
> corrections (R4), object records and mask (R6), trace (R7), full error reporting (R8) and the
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
