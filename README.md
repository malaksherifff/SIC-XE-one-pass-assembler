# SIC/XE One-Pass Assembler

**Team:** Mohamed Mazen Elagamy, Lojan Essam Farouk, Malak Sherif

A one-pass assembler for a modified SIC/XE machine, written in Python. It reads an assembly source file, moves variable definitions to the top of the program to remove as many forward references as possible, and then assembles the result in a single pass. The outputs are an object program (H, T and E records), a trace file and the rearranged source.

The rules implemented here come from the course specification, `docs/Project_ONE_PASS.pdf`. Where this README and the PDF disagree, the PDF is correct.

## Status

Complete and tested (288 unit tests):

- instruction table, parser, statement sizing, address counter
- source rearranger and its report (R1)
- symbol table and literal table with forward-reference lists (R2)
- encoder for all six formats and the data directives (R3)
- forward references, dummy zeros and correction records (R4)
- literal pools at `LTORG` and `END` with their corrections (R5)
- H, T and E records with the half-byte relocation mask (R6)
- trace file (R7)
- error reporting on the console and in the trace (R8)
- command line that writes the three output files
- extra: plain SIC and two-pass modes (`--sic`, `--two-pass`, or the Machine and Passes selectors in the GUI)
- extra: a two-pass SIC/XE mode for comparison (`--two-pass`)
- extra: a two-pass plain SIC mode (`--sic --two-pass`)

For `TESTFW.txt` the object program is identical to the reference file `input/TESTFW_expected_obj.txt`.

Bonus graphical interface: complete (see `webapp.py` below). Report: `docs/Submission_Report.pdf`.

## Requirements

Python 3.10 or newer. The assembler and command line use only the standard library; nothing to build. The GUI (bonus) needs `pywebview` (`py -m pip install pywebview`); without it, `--gui` falls back to the simple tkinter window. Run every command from the project root. On macOS and Linux use `python3` in place of `py`.

## Usage

| Task | Command |
| --- | --- |
| Open the GUI | `py main.py` |
| Open the GUI with a file loaded | `py main.py --gui input\TESTFW.txt` |
| Assemble a file (output goes to `output\`) | `py main.py input\TESTFW.txt` |
| Assemble into another folder | `py main.py input\TESTFW.txt -o results` |
| Assemble for plain SIC (extra) | `py main.py --sic PROG.txt` |
| Open the GUI in SIC mode | `py main.py --gui --sic PROG.txt` |
| Assemble SIC/XE in two passes (extra) | `py main.py --two-pass input\TESTFW.txt` |
| Assemble SIC in two passes (extra) | `py main.py --sic --two-pass PROG.txt` |
| Run all tests | `py -m unittest discover -v` |
| Run one test file | `py -m unittest tests.test_encoder -v` |
| Print the address of every line in a source file | `py -m tests.show_locctr input\TEST_REARRANGE.txt` |

`main.py` prints the program name, start address, length and entry point, then every error with its line number, then the names of the files it wrote. The exit code is 0 with no errors, 1 when the source has errors and 2 when a file cannot be read or written.

### Output files

For a source file `NAME.txt` the assembler writes:

| File | Contents |
| --- | --- |
| `NAME_student_obj.txt` | the object program: H, T records in the order produced, E |
| `NAME_student_trace.txt` | the rearrangement report, then the state after every line, then all errors |
| `NAME_student_rearranged.txt` | the rearranged source |

The files for `TESTFW.txt` are in `output/`.

## The target machine

| Format | Size | Written as | Notes |
| --- | --- | --- | --- |
| 1 | 1 byte | `FIX` | Opcode only |
| 2 | 2 bytes | `ADDR A,S` | Register operands |
| 3 | 3 bytes | `LDA BUF` | Labels are PC-relative, displacement -2048 to 2047. A number (`#5`, `#4095`) is used as it is, 0 to 4095. No base register |
| 4 | 4 bytes | `+LDA BUF` | 20-bit address, e = 1 |
| 5 | 3 bytes | `ADDK X,5` | ADDK is F8, SUBK is F9. Registers A, X, L, B, S, T. Constant 0 to 255 |
| 6 | 3 bytes | `&LDA BUF` | 16-bit direct address, n = i = 0. `,X`, `#` and `@` are errors |

Directives: `START`, `END`, `LTORG`, `RESW`, `RESB`, `WORD`, `BYTE`. Literals are written `=C'...'` or `=X'...'`; identical text is one table entry, and the pool is placed at each `LTORG` and at `END`. `START` takes a hexadecimal value. `RESW`, `RESB`, `WORD` and `#n` take decimal values.

The instruction set is the standard SIC/XE table without `SIO`, `HIO` and `TIO`, plus `ADDK` and `SUBK`. Not supported: SIC compatibility inside a SIC/XE program (n = i = 0 is how format 6 is recognised; plain SIC programs use the separate SIC mode below), `BASE`, `NOBASE`, `EQU`, `ORG`, `USE`, `CSECT` and expressions in operands.

## SIC mode (extra feature)

The assignment is SIC/XE only. As extras, the assembler supports plain SIC and two-pass assembly. In the GUI, choose the machine and pass count independently using the **Machine** and **Passes** selectors in the top bar. For example, choose **SIC** plus **Two** for two-pass plain SIC. Without changing either selector, SIC/XE remains one-pass and TESTFW still matches its reference file.

| | SIC/XE (default) | SIC (`--sic`) |
| --- | --- | --- |
| Instructions | formats 1 to 6 | always 3 bytes: opcode (8 bits), x (1 bit), address (15 bits) |
| Addressing | PC-relative, `#`, `@`, `+`, `&` | direct only, `,X` allowed; `#`, `@`, `+`, `&` are errors |
| Instruction set | full table | the SIC subset (`LDA`, `STA`, `JSUB`, `TIX`, `RSUB` ...); `CLEAR`, `LDB` ... are errors |
| Memory | 1 MB | 32 KB, an address above `7FFF` is an error |
| Rearrangement | a variable stays if a format 3 reference would go out of range | every variable moves (no range limit) |
| Relocation mask | half-bytes from the end of the record (`01F`, `00F`, `03F`) | one bit per 3-byte word from the left, up to 10 words per record (`3DC`, `FC0`); a correction is `800` |
| `END` operand | a label | a label or a hex address (`END 0000`) |

Forward references, corrections, literals and the trace work as in SIC/XE; a SIC correction rewrites the whole 3-byte word. The code is in `model/sic.py` (instruction table, sizing, encoding) and `model/sic_records.py` (the per-word mask); the assembler picks them when `sic=True`.

## Two-pass mode (extra feature)

The assignment asks for one pass. For comparison, `py main.py --two-pass FILE` (or **Two** under **Passes** in the GUI) assembles SIC/XE the classic two-pass way. Add `--sic` to assemble a plain SIC program in two passes (`model/two_pass.py`):

- **Pass 1** walks the rearranged source and only counts addresses: every label goes into SYMTAB, every literal pool gets its addresses, and each statement's LOCCTR is saved. No code is written.
- **Pass 2** uses those saved LOCCTR values while encoding with the complete tables; it does not recalculate line addresses. There are no dummy zeros, pending reference lists, or correction records. A name that is still unknown is an error on the line that uses it.

| | One-pass (default) | Two-pass (`--two-pass`) |
| --- | --- | --- |
| Reads the source | once | twice |
| Forward reference | dummy zeros, then a correction record | written correctly the first time |
| TESTFW object program | 11 lines (4 corrections) | 9 lines (no corrections) |
| Memory after loading | | byte for byte the same (checked for every error-free file in `input/`) |

The encoder, the record writer, the masks and the rearrangement are selected for the requested machine, so the shared pass logic only changes when an address becomes known. One small difference with errors: one-pass has already written dummy zeros before it finds that a correction is impossible, two-pass writes nothing for that line.

## GUI themes

The sidebar **Appearance** picker offers Midnight, Light, Sunset Arcade, Cold Industrial, Arctic Glass, Matrix Terminal, Retro Home Computer, Blueprint Drafting Board, and Engineer's Field Notebook. The choice is saved locally between launches. Each palette keeps the same semantic colors for pending references, resolved symbols, literals, relocation, and errors; terminal-style themes use bundled fonts with system fallbacks.

## How it works

```
source file
   -> parser        lines -> Statement objects
   -> rearranger    R1: variables moved after START, report of what moved or why not
   -> assembler     ONE pass over the rearranged source:
                    LOCCTR, SYMTAB, LITTAB, encoder, forward references,
                    literal pools, object records, one Step per line
   -> controller    writes NAME_student_obj.txt, _trace.txt, _rearranged.txt
```

1. **Parse.** `parser.py` splits each line into label, mnemonic, operand and comment.
2. **Rearrange (R1).** Labeled `RESW`, `RESB`, `BYTE` and `WORD` (with a decimal constant) are moved to just after `START`, keeping their order. A variable stays in place if moving it would push a format 3 reference that was in range out of range. A `WORD` whose operand is a label is never moved, and neither is unlabeled data. The report says, for each variable, whether it moved and, if not, which instruction prevented it.
3. **Assemble in one pass.** For each statement the assembler defines its label, encodes it, records any forward reference and adds the code to the open T record. After each line it stores a `Step`: a snapshot of LOCCTR, the code, SYMTAB, LITTAB and the records so far. The trace (and later the GUI) is built from these steps.

**Forward references (R4).** When an instruction uses a name that is not defined yet, the encoder writes dummy zeros in the address field (format 3 keeps p = 1, format 4 keeps e = 1) and the assembler adds the instruction's address and statement to that name's reference list. When the label is reached, and only if its list is not empty, the assembler flushes the open T record, encodes each listed instruction again at its original address, and writes each result as its own correction T record, in list order. A label with no pending references does not cut the record (see `PTR2` in `TESTFW`).

**Literals (R5).** The first use of a literal is a forward reference. At `LTORG` and `END` the pool bytes are added to the open T record, the record is flushed, and the corrections are written literal by literal in pool order, each in reference order. A use after the pool is placed is a backward reference.

**Object records and relocation mask (R6).** A T record holds at most 30 bytes. A gap in addresses (after `RESW` or `RESB`) starts a new record, and a record is cut immediately after any item that holds a final address. The mask has three hex digits and counts half-bytes from the end of the record; because the relocatable item is always last, the record's mask is that item's mask.

| Item | Mask |
| --- | --- |
| Format 4 with a final address | `01F` |
| Format 6 with a final address | `00F` |
| `WORD` holding a final address | `03F` |
| Everything else, including format 3 corrections and items written with dummy zeros | `000` |

Records are written without spaces, as in the reference file: `T0000050303F000002`.

**Errors (R8).** A statement with an error produces no code, but LOCCTR still advances by the size the statement would have had, so later addresses are unaffected. A correction that cannot be made (format 3 out of range, format 6 above FFFF) is reported and not written. Every symbol still undefined at `END` is an error. Errors are reported on the console and in the trace in line order, with the line number in the rearranged source and, when the rearranger moved the line, its number in the original file: `line 4 (source line 3): ...`.

**Entry point and length.** The E record holds the address of the `END` operand, or the first executable instruction if `END` has none. The program length is the final LOCCTR minus the start address, including literal pools.

## Project layout

```
main.py             command line entry point
controller/
  controller.py     assembles a file and writes the three output files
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
  sic.py            extra: SIC mode instruction table, sizing and encoding
  sic_records.py    extra: SIC T records with one relocation bit per word
  two_pass.py       extra: SIC/XE or SIC in two passes (pass 1 tables, pass 2 code)
  assembler.py      the one-pass main loop (R4, R5, R8)
  trace.py          R7: trace file
  anatomy.py        GUI only: splits one line's code into labelled bit fields
controller/snapshot.py  GUI only: the whole assembly as JSON, one entry per step
controller/troubleshoot.py  GUI only: explains each error message (rule, why, how to fix)
view/webapp.py      graphical interface (bonus): opens view/web in a pywebview window
view/web/           the GUI's HTML, CSS and JavaScript (no build step)
view/gui.py         older tkinter interface, used when pywebview is missing
input/              test programs and the TESTFW reference object file
tests/              unit tests, one file per module
docs/               course specification
output/             generated files
```

## Modules

**`optab.py`.** `OPTAB` maps each mnemonic to `Instruction(opcode, format, size)`. Formats 1, 2, 3 and 5 are written by hand; a loop adds `+NAME` (format 4) and `&NAME` (format 6) for every format 3 instruction, 137 entries in all. `REGTAB` holds the register numbers.

**`parser.py`.** `parse_line` returns a `Statement(line_number, label, mnemonic, operand, raw_line, comment)`, or `None` for blank lines and comment lines starting with `.`. A line that starts with whitespace has no label. Spaces inside quotes belong to the field (`C'HELLO WORLD'`).

**`sizing.py`.** `statement_size` returns `(size, error)`. On an error it still returns the size the statement would have had.

**`locctr.py`.** Assigns an address to every statement. It is a preliminary pass used only by the rearranger to try layouts; the assembler keeps its own LOCCTR.

**`rearranger.py`.** Keeps a watch list of format 3 instructions that were in range in the original layout. It tries each variable in original order, computes the trial layout with `compute_locctr`, and re-checks the whole watch list, because moving one variable can break a reference to another. `rearrange(statements)` returns the new order and a `MoveReport` per variable; `rearranged_text` writes the new source.

**`tables.py`.** One `Symbol` per name and one `LiteralEntry` per distinct literal, each with a list of pending references (oldest first). `use(name, address, statement)` returns the address, or records a reference and returns `None`. `SymbolTable.define(name, address)` returns the references to correct (possibly an empty list), or `None` for a duplicate label.

**`literals.py`.** `place_pool(table, locctr)` places every waiting literal and returns the pool items (address, bytes, references) and the new LOCCTR. A bad literal gets no bytes but still takes its space.

**`encoder.py`.** `encode(statement, address, symtab, littab)` returns `EncodeResult(code, error, relocatable, undefined)`. `code` is empty when there is an error. `relocatable` is true only for a format 4, format 6 or `WORD` item that holds a final address. `undefined` is the label or literal that is not known yet. The encoder only reads the tables, so encoding the same statement again for a correction is safe.

**`records.py`.** `ObjectWriter` keeps one open T record. `add(address, code, mask)` writes an item and applies the cutting rules, `flush()` closes the open record, `correction(...)` writes one correction record, `snapshot()` gives the records so far for the trace, and `finish(length, entry)` returns the whole object file.

**`assembler.py`.** `assemble_file(path)` parses, rearranges and assembles a file and returns an `AssemblyResult`: program name, start, length, entry point, the object file lines, one `Step` per line, the errors, the R1 report and the rearranged source.

**`trace.py`.** `trace_text(result)` builds the trace from the steps; `save_trace(result, path)` writes it.

**`controller.py`.** `assemble(source)` returns the `AssemblyResult` without writing anything; `assemble_to_files(source, output_dir)` also writes the three output files. Both the command line and the GUI use these.

**`webapp.py` and `web/`** (bonus). A debugger-style window. Python sends the page one JSON snapshot (`controller/snapshot.py`) with every step of the assembly: the line, LOCCTR, object code, SYMTAB and LITTAB with pending references, the records written so far, and an "instruction anatomy" (`model/anatomy.py`) that splits the code into its bit fields with a one-line explanation. The page only displays that data; it never parses the trace text. The window has:

- **Start screen.** Shown when no file is given (and from the logo): drop a source file anywhere on the window, open one, or pick one of the samples in `input/`.
- **Debugger.** The source with the current line, its instruction anatomy, SYMTAB, LITTAB and the object records, with playback controls and a timeline that marks forward references, corrections, literal pools and errors. When a label is defined, green lines connect it to every line it patches, and the patched digits flip from the dummy zeros to the real address. Hovering an instruction draws an arrow to the line it addresses, with the calculation (for example `PC 001B + 009 = 0024`).
- **Rearrangement (R1).** The original and rearranged source side by side, with a connector for every variable that moved and the reason each one that stayed could not move.
- **Object Program (R6).** Every record split into its fields, what each correction patches and which half-bytes the mask relocates, next to the exact object file text.
- **Loader / Memory.** Loads the T records into memory one at a time: correction records visibly overwrite the dummy zeros, and entering another load address relocates every field the mask marks. Click a byte to open the line that wrote it.
- **Errors drawer.** Every error with its line. Clicking one jumps to the line and explains it: the rule, why it is an error and how to fix it (`controller/troubleshoot.py`).

For UI work without the desktop window, serve `view/web` with `py -m http.server 8765 --directory view\web` and open `http://localhost:8765/?file=testfw` (without `file` the start screen is shown). The page then loads `view/web/dev/testfw.json`, regenerated with `py -m controller.snapshot input\TESTFW.txt > view\web\dev\testfw.json` (likewise `test_rearrange.json` and `test_custom.json`).

**`gui.py`** (fallback). A tkinter window that shows the trace live instead of a file. The *Assignment (R1-R8)* tab has one panel per requirement: the trace rows (R7), the rearrangement report and rearranged source (R1), SYMTAB and LITTAB with pending references (R2), the object program so far with new records in green and the open T record in orange (R6), and the errors (R8, click one to jump to its line). Select a row or use Prev/Next to step through the assembly. *Export deliverables* writes the three output files.

## Testing

`py -m unittest discover -v` runs all 288 tests. Each module has its own test file in `tests/`. The most important ones:

- `test_assembler` and `test_main` assemble `input/TESTFW.txt` and compare the object program with `input/TESTFW_expected_obj.txt`, line by line.
- `test_records` replays TESTFW through the record writer and checks every cutting and mask rule, including the example record from the PDF.
- `test_two_pass` checks that TESTFW and every error-free file in `input/` load into the same memory in one and two passes, with no corrections and no pending references in two-pass mode.
- `test_sic` covers SIC mode: encoding, the SIC/XE-only errors, the 15-bit limit, the per-word masks on the Prog1 exercise and the snapshot.
- `test_rearranger_big` runs the rearranger on `input/TEST_REARRANGE.txt` and checks which variables move and why, and that every format 3 instruction that was in range before the move is still in range afterwards.

Test programs in `input/`:

- `TESTFW.txt`: the course test file, with `TESTFW_expected_obj.txt`, its reference object program.
- `TEST_CUSTOM.txt`: a general program with forward references, literals, `LTORG` and all formats.
- `TEST_REARRANGE.txt`: many late variable definitions, variables that must stay in place, and an example of every error.

## Assumptions

These are points the specification leaves open. Each is a single decision in the code and is easy to change.

- A T record is cut when a label with pending references is defined (before its corrections), not when a forward reference is used. The reference object program for `TESTFW` follows this.
- An immediate constant in a format 3 instruction uses the same range as a displacement (-2048 to 2047).
- `&RSUB` encodes as `4C 00 00`.
- A labeled data line with a bad operand still counts as a variable and is moved.
- `WORD 3,4,70` (a list) is not a variable and is a bad operand.
- Source fields are separated by whitespace, as in `TESTFW.txt`.

## Deliverables (from the PDF)

| Deliverable | Where |
| --- | --- |
| Source code and this README | this repository |
| `TESTFW_student_obj.txt` | `output/` |
| `TESTFW_student_trace.txt` | `output/` |
| `TESTFW_student_rearranged.txt` | `output/` |
| Report | not written yet |

Bonus: a graphical interface instead of the trace file, and early delivery by 8 December 2026.
