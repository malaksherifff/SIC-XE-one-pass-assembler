"""The trace file (R7).

The assembler already stores a Step for every line (see assembler.py): the
address, the object code, what happened, a copy of SYMTAB and LITTAB, and the
records written so far. This file only turns those steps into text, so the
trace file and the GUI always show the same thing.

Layout:
- the rearrangement report (R1) at the top,
- one block per line of the rearranged source: line number, LOCCTR, statement,
  object code, notes, SYMTAB, LITTAB, records so far (open T record marked;
  at END the whole object program with its E record),
- a list of all errors at the bottom (R8).
"""

import re
from pathlib import Path

from model.assembler import AssemblyResult, LiteralRow, Step, SymbolRow
from model.rearranger import MoveReport

RULE = "=" * 70
LINE = "-" * 70


def error_text(result: AssemblyResult, error: str) -> str:
    """An error with the line number used in the trace (rearranged source).

    Errors are recorded with the line number in the original file. After
    rearranging, the same statement may sit on another line, so both are
    shown: "line 4 (source line 3): ...". When they are equal, only one.
    """
    match = re.match(r"line (\d+): (.*)$", error, re.S)
    if not match:
        return error
    source_line, message = int(match.group(1)), match.group(2)
    code_steps = [step for step in result.steps if step.pass_number != 1]   # two-pass: number by pass 2
    number = next((k for k, step in enumerate(code_steps, start=1)
                   if step.line_number == source_line), None)
    if number is None or number == source_line:
        return error
    return f"line {number} (source line {source_line}): {message}"


def error_texts(result: AssemblyResult) -> list[str]:
    """Every error as error_text() writes it, in line order (rearranged source)."""
    def line_of(text: str) -> int:
        match = re.match(r"line (\d+)", text)
        return int(match.group(1)) if match else 0
    return sorted((error_text(result, e) for e in result.errors), key=line_of)


def _hex_address(address: int | None) -> str:
    return "----" if address is None else f"{address:04X}"


def _pending(addresses: list[int]) -> str:
    """Pending references as instruction addresses, oldest first."""
    return " ".join(f"{a:04X}" for a in addresses) or "-"


def rearrangement_report(report: list[MoveReport]) -> list[str]:
    lines = ["REARRANGEMENT REPORT (R1)", RULE]
    if not report:
        lines.append("  no variables in the program")
    for row in report:
        result = "moved" if row.moved else f"not moved: {row.reason}"
        lines.append(f"  {row.label:<8} (line {row.line_number:>3})  {result}")
    lines.append("")
    return lines


def symtab_lines(rows: list[SymbolRow]) -> list[str]:
    lines = ["  SYMTAB", f"    {'Name':<8} {'Address':<8} {'Defined':<8} Pending refs"]
    if not rows:
        lines.append("    (empty)")
    for s in rows:
        lines.append(f"    {s.name:<8} {_hex_address(s.address):<8} "
                     f"{'yes' if s.defined else 'no':<8} {_pending(s.pending)}")
    return lines


def littab_lines(rows: list[LiteralRow]) -> list[str]:
    lines = ["  LITTAB", f"    {'Literal':<12} {'Length':<7} {'Address':<8} {'Placed':<7} Pending refs"]
    if not rows:
        lines.append("    (empty)")
    for e in rows:
        lines.append(f"    {e.text:<12} {e.length:<7} {_hex_address(e.address):<8} "
                     f"{'yes' if e.placed else 'no':<7} {_pending(e.pending)}")
    return lines


def step_lines(number: int, step: Step) -> list[str]:
    """One block of the trace: the state AFTER this line.

    `number` is the line's number in the rearranged source; the original
    source line number is shown too, because errors refer to it.
    """
    lines = [f"Line {number:<4} (source line {step.line_number:>3})  "
             f"LOCCTR {step.address:04X}   {step.source.strip()}",
             f"  Object code: {step.code or '-'}"]
    lines += [f"  {note}" for note in step.notes]
    lines += symtab_lines(step.symbols)
    lines += littab_lines(step.literals)
    lines.append("  Records")
    lines += [f"    {record}" for record in step.records]
    if step.pass_number == 1:
        lines.append("    (none: pass 1 writes no records)")
    lines.append(LINE)
    return lines


PASS_HEADINGS = {
    1: "PASS 1: LOCCTR walks the program and SYMTAB/LITTAB fill up (no object code, no records)",
    2: "PASS 2: LOCCTR starts again; every line is encoded with the full SYMTAB and LITTAB",
}


def trace_text(result: AssemblyResult) -> str:
    lines = (["MODE: SIC (3-byte instructions, 15-bit direct addresses, "
               "one relocation bit per word)", ""] if result.sic else [])
    if result.two_pass:
        machine = "SIC" if result.sic else "SIC/XE"
        lines += [f"MODE: TWO-PASS {machine} (pass 1 fills SYMTAB and LITTAB, pass 2 writes the code: "
                  "no dummy zeros, no correction records)", ""]
    lines += rearrangement_report(result.report) + ["ASSEMBLY TRACE", RULE]
    number, current_pass = 0, 0
    for step in result.steps:
        if step.pass_number != current_pass:        # two-pass mode: a heading before each pass
            current_pass, number = step.pass_number, 0
            lines += [PASS_HEADINGS[current_pass], LINE]
        number += 1
        lines += step_lines(number, step)
    lines += ["", f"ERRORS ({len(result.errors)})", RULE]
    lines += [f"  {text}" for text in error_texts(result)] or ["  none"]
    return "\n".join(lines) + "\n"


def save_trace(result: AssemblyResult, path: str) -> None:
    Path(path).write_text(trace_text(result), encoding="utf-8")
