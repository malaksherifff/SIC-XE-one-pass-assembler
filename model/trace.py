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

from pathlib import Path

from model.assembler import AssemblyResult, LiteralRow, Step, SymbolRow
from model.rearranger import MoveReport

RULE = "=" * 70
LINE = "-" * 70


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
    lines.append(LINE)
    return lines


def trace_text(result: AssemblyResult) -> str:
    lines = rearrangement_report(result.report) + ["ASSEMBLY TRACE", RULE]
    for number, step in enumerate(result.steps, start=1):
        lines += step_lines(number, step)
    lines += ["", f"ERRORS ({len(result.errors)})", RULE]
    lines += [f"  {error}" for error in result.errors] or ["  none"]
    return "\n".join(lines) + "\n"


def save_trace(result: AssemblyResult, path: str) -> None:
    Path(path).write_text(trace_text(result), encoding="utf-8")
