"""Two-pass SIC/XE assembly (extra feature, for comparison with the one-pass assembler).

The assignment asks for a ONE-pass assembler: a name used before its label is
written as dummy zeros and patched later by a correction record (R4). The
classic textbook assembler reads the source twice instead:

  Pass 1  walks the (rearranged) source once, only counting addresses: every
          label goes into SYMTAB and every literal pool gets its addresses.
          No code is written.
  Pass 2  walks the source again and encodes every line with the FULL tables.
          Every name is known, so there are no dummy zeros, no pending
          reference lists and no correction records.

Pass 2 is the normal one-pass loop of assembler.py with two changes: labels are
not defined again (pass 1 did it), and a literal pool writes the literals pass
1 already placed there. The encoder, the record writer and the masks are the
same, so after loading, memory is byte for byte the same as in one-pass mode.
"""

from model.assembler import Assembler, AssemblyResult
from model.literals import PoolItem, place_pool
from model.operands import parse_memory_operand
from model.parser import Statement, parse_file
from model.rearranger import rearrange, rearranged_text


class TwoPassAssembler(Assembler):
    def __init__(self, statements: list[Statement]) -> None:
        super().__init__(statements)            # always SIC/XE
        self._pools: list[tuple[list[PoolItem], int]] = []   # pool items and LOCCTR after, per LTORG/END
        self._pass1_errors: list[tuple[int, str]] = []

    def run(self) -> AssemblyResult:
        self._pass1()
        self._notes.append(f"pass 1: {len(self.symtab.rows())} labels and "
                           f"{len(self.littab.rows())} literals known before any code is written")
        for line_number, message in self._pass1_errors:
            self._error(line_number, message)
        result = super().run()                  # pass 2: the usual loop, with full tables
        result.two_pass = True
        return result

    # ---- pass 1: addresses only ----

    def _pass1(self) -> None:
        statements = self.statements
        locctr = 0
        body = statements
        if statements and statements[0].mnemonic == "START":
            locctr = _hex_or_zero(statements[0].operand)
            body = statements[1:]
        for statement in body:
            if statement.label and self.symtab.define(statement.label, locctr) is None:
                self._pass1_errors.append((statement.line_number, f"duplicate label {statement.label}"))
            if statement.mnemonic in ("LTORG", "END"):
                items, locctr = place_pool(self.littab, locctr)
                self._pools.append((items, locctr))
                if statement.mnemonic == "END":
                    break
                continue
            literal = _literal_of(statement)
            if literal is not None:
                self.littab.use(literal, locctr, statement)
            size, _ = self.size_of(statement)
            locctr += size
        # place_pool hands the literal references over; pass 2 needs none of them

    # ---- pass 2: changes to the one-pass loop ----

    def _define_label(self, statement: Statement) -> None:
        """Labels were all defined in pass 1 (duplicates reported there)."""

    def _assemble(self, statement: Statement) -> bytes:
        if statement.mnemonic not in ("START", "LTORG") and statement.mnemonic in self.instructions:
            result = self.encode(statement, self.locctr, self.symtab, self.littab)
            if not result.error and result.undefined is not None:
                # after pass 1 a name that is still unknown is never defined
                if self.first_instruction is None:
                    self.first_instruction = self.locctr
                self._error(statement.line_number, f"undefined symbol {result.undefined}")
                self.locctr += self.size_of(statement)[0]
                return b""
        return super()._assemble(statement)

    def _place_pool(self) -> bytes:
        """Write the literals pass 1 placed at this LTORG/END. No corrections follow."""
        items, new_locctr = self._pools.pop(0) if self._pools else ([], self.locctr)
        if not items:
            return b""
        self._notes.append(f"literal pool written at {self.locctr:06X} (addresses from pass 1)")
        pool = b""
        for item in items:
            if item.data is not None:
                self.writer.add(item.address, item.data)
                pool += item.data
        self.locctr = new_locctr
        return pool


def _literal_of(statement: Statement) -> str | None:
    if not statement.operand or "=" not in statement.operand:
        return None
    operand, error = parse_memory_operand(statement.operand)
    return operand.name if operand is not None and not error and operand.kind == "literal" else None


def _hex_or_zero(text: str | None) -> int:
    try:
        return int(text, 16) if text else 0
    except ValueError:
        return 0                                 # pass 2 reports the bad START


def assemble_file_two_pass(path: str) -> AssemblyResult:
    """Parse, rearrange (R1, as in one-pass mode) and assemble a file in two passes."""
    rearranged = rearrange(parse_file(path))
    result = TwoPassAssembler(rearranged.statements).run()
    result.report = rearranged.report
    result.rearranged_source = rearranged_text(rearranged.statements)
    return result
