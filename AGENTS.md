# Modified SIC/XE one-pass assembler

Build the assembler in Python and follow the [official assignment specification](docs/Project_ONE_PASS.pdf) strictly. Use the PDF for instruction layouts, record fields, and detailed rules.

## Assignment requirements

- **Source and directives (R1, R3).** Follow the source layout in `TESTFW.txt`. Support `START`, `END`, `LTORG`, `RESW`, `RESB`, `WORD`, and `BYTE`. The assignment excludes `BASE`, `NOBASE`, `EQU`, `ORG`, `USE`, `CSECT`, operand expressions, and SIC compatibility mode.
- **Source rearrangement (R1).** Keep `START` first and `END` last, preserving the `END` operand and the relative order of instructions and `LTORG`. Move eligible labeled `RESW`, `RESB`, decimal `WORD`, and `BYTE` definitions just after `START`, preserving their relative order. Leave unlabeled data and label-valued `WORD` statements in place. Preserve valid Format 3 PC-relative references without changing instruction formats. Write the rearranged source and report each move decision, including the instruction that blocked a move where applicable. Use the address of the `END` operand as the entry point, or the first executable instruction when the operand is omitted.
- **Tables and encoding (R2, R3).** Use one LOCCTR initialized by `START`. Track symbol addresses, definition status, and pending references. Track literal text, length, address, placement status, and pending references. Encode Formats 1–6 and the supported data directives. Use the standard SIC/XE opcode table with `SIO`, `HIO`, and `TIO` excluded and `ADDK` (F8) and `SUBK` (F9) added. Format 4 uses `+`. Format 5 uses an unprefixed mnemonic, one of A, X, L, B, S, T, and a constant from 0 through 255. Format 6 uses `&` and a direct 16-bit address, with no indexed, immediate, or indirect addressing. Reject prefixes on Formats 1, 2, and 5.
- **Forward references and literals (R4, R5).** During the single assembly pass over the rearranged source, emit dummy zeros for unresolved address or displacement fields and track references in encounter order. At symbol definition, flush the open text record before emitting a correction T record for each resolvable reference. Each correction starts at the original address and contains the complete instruction or label-valued word. Deduplicate literals by identical text and place pending literals in first-use order at `LTORG` or `END`. Emit pool bytes before their corrections and process corrections in pool order, then reference order. Report unresolved symbols at `END` and corrections that cannot be encoded.
- **Object records and relocation (R6).** Write H, T, and E records using the specified field widths and record ordering. Use a three-hex-digit relocation mask counted in half-bytes from the end of the T record. End the record immediately after a relocatable item. Use `01F` for a final Format 4 address, `00F` for a final Format 6 address, `03F` for a word containing a final address, and `000` for records with no relocation, including dummy fields and Format 3 corrections.
- **Trace and errors (R7, R8).** Begin the trace with the rearrangement report. After each rearranged source line, show its line number, LOCCTR, statement, generated code, full symbol and literal tables with pending references, and records produced so far. Mark the open T record and show the E record at `END`. Report assignment-defined errors with line numbers in the trace and on the console. An erroneous statement emits no code and advances LOCCTR by the size it would have occupied.
- **Submission.** Package the source, build and run README, submission report, and the three outputs for `TESTFW.txt` in one archive. Use the required names `TESTFW_student_obj.txt`, `TESTFW_student_trace.txt`, and `TESTFW_student_rearranged.txt`. The GUI is optional.

## Architecture

- Use MVC and keep assembler logic independent of the future GUI.
- Put each major component in a separate Python module.
- Use dictionaries for OPTAB, SYMTAB, and LITTAB, with dataclasses for their entries.
- Keep separate OPTAB entries for Formats 3, 4, and 6. Generate the prefixed Format 4 and Format 6 entries automatically.
- Use linked lists for pending forward references.
- Rearrange the source before the actual one-pass assembly.
- Use the Python standard library wherever possible.

## Implementation sequence

1. OPTAB, REGTAB, and assembler directives.
2. Assembly text file reader and parser.
3. Statement memory size calculator.
4. Preliminary address calculations and source rearrangement.
5. LOCCTR, SYMTAB, and LITTAB management.
6. Object code generation for all six formats and addressing modes.
7. Forward references, dummy zeros, and correction records.
8. Literal pool management.
9. HTE records and relocation masks.
10. Trace generation and error handling.
11. Integration testing.
12. Optional GUI.

## Development rules

- Implement only the explicitly requested component. The sequence above does not authorize later steps.
- Keep the code readable for computer engineering students and avoid unnecessary complexity.
- Explain the purpose and logic of every new file, class, and function when delivering a component.
- Write and run automated unit tests for each implemented component. Report the test results.
- Do not commit, push, or merge without explicit permission.
- Report ambiguities and missing inputs before making an implementation decision that depends on them.

## Open specification questions

- R6 mentions cutting a T record when a forward reference is encountered, while R4 describes writing dummy bytes into the current T record and flushing at symbol definition before corrections. Clarify whether first encountering an unresolved reference also forces a record break.
- The PDF refers to `TESTFW.txt` for the source layout and submission outputs. The file is currently absent from this checkout.
