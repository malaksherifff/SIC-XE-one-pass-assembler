"""The trace file (R7).

The trace starts with the rearrangement report, then shows one block for every
line of the rearranged source:
- the line number, LOCCTR and statement,
- the object code the line produced, and any messages (errors, corrections),
- the full SYMTAB (name, address, defined, pending references),
- the full literal table (text, length, address, placed, pending references),
- the H and T records written so far (the open T record marked), and at END
  the finished object program with its E record.

This file only formats text. The main loop calls add_line() after each line
and passes in what happened; nothing here changes a table or a record.
"""

from pathlib import Path

from model.parser import Statement
from model.rearranger import MoveReport
from model.tables import LiteralTable, Reference, SymbolTable

RULE = "=" * 70


def _hex_address(address: int | None) -> str:
    return "----" if address is None else f"{address:04X}"


def _pending(references: list[Reference]) -> str:
    """Pending references as instruction addresses, oldest first."""
    return " ".join(f"{r.address:04X}" for r in references) or "-"


def rearrangement_report(report: list[MoveReport]) -> list[str]:
    lines = ["REARRANGEMENT REPORT (R1)", RULE]
    if not report:
        lines.append("  no variables in the program")
    for row in report:
        result = "moved" if row.moved else f"not moved: {row.reason}"
        lines.append(f"  {row.label:<8} (line {row.line_number:>3})  {result}")
    lines.append("")
    return lines


def symtab_lines(symtab: SymbolTable) -> list[str]:
    lines = ["  SYMTAB", f"    {'Name':<8} {'Address':<8} {'Defined':<8} Pending refs"]
    rows = symtab.rows()
    if not rows:
        lines.append("    (empty)")
    for s in rows:
        lines.append(f"    {s.name:<8} {_hex_address(s.address):<8} "
                     f"{'yes' if s.defined else 'no':<8} {_pending(s.references)}")
    return lines


def littab_lines(littab: LiteralTable) -> list[str]:
    lines = ["  LITTAB", f"    {'Literal':<12} {'Length':<7} {'Address':<8} {'Placed':<7} Pending refs"]
    rows = littab.rows()
    if not rows:
        lines.append("    (empty)")
    for e in rows:
        lines.append(f"    {e.text:<12} {e.length:<7} {_hex_address(e.address):<8} "
                     f"{'yes' if e.placed else 'no':<7} {_pending(e.references)}")
    return lines


def statement_text(statement: Statement) -> str:
    """label, mnemonic and operand in fixed columns."""
    return f"{statement.label or '':<8}{statement.mnemonic:<8}{statement.operand or ''}".rstrip()


class Trace:
    def __init__(self, report: list[MoveReport]) -> None:
        self.lines: list[str] = rearrangement_report(report) + ["ASSEMBLY TRACE", RULE]

    def add_line(self, line_number: int, locctr: int, statement: Statement,
                 code: bytes, messages: list[str],
                 symtab: SymbolTable, littab: LiteralTable,
                 records: list[str]) -> None:
        """One block of the trace, the state AFTER this line.

        line_number: the line's number in the rearranged source.
        locctr:      the statement's address (LOCCTR when the line was read).
        code:        the bytes this line wrote (b"" for none, e.g. RESW or an error).
        messages:    errors, dummy zeros, corrections... one string each.
        records:     ObjectWriter.snapshot() normally; at END the finished
                     object program (ObjectWriter.finish()).
        """
        self.lines.append(f"Line {line_number:<4} LOCCTR {locctr:04X}   {statement_text(statement)}")
        self.lines.append(f"  Object code: {code.hex().upper() if code else '-'}")
        for message in messages:
            self.lines.append(f"  {message}")
        self.lines += symtab_lines(symtab)
        self.lines += littab_lines(littab)
        self.lines.append("  Records")
        self.lines += [f"    {record}" for record in records]
        self.lines.append("-" * 70)

    def text(self) -> str:
        return "\n".join(self.lines) + "\n"

    def save(self, path: str) -> None:
        Path(path).write_text(self.text(), encoding="utf-8")
