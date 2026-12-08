"""Two-pass SIC/XE or SIC assembly (extra feature, for comparison with one-pass).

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
1 already placed there. The assembler selects the SIC or SIC/XE encoder,
record writer and masks, so memory after loading matches one-pass mode.
"""

from dataclasses import replace

from model.assembler import Assembler, AssemblyResult
from model.literals import PoolItem, place_pool
from model.operands import parse_memory_operand
from model.parser import Statement, parse_file
from model.rearranger import rearrange, rearranged_text


class TwoPassAssembler(Assembler):
    """Run the shared two-pass algorithm using either machine's assembler rules."""

    def __init__(self, statements: list[Statement], sic: bool = False) -> None:
        # The base assembler selects SIC sizing, encoding and records when requested.
        super().__init__(statements, sic=sic)
        self._pools: list[tuple[list[PoolItem], int]] = []   # pool items and LOCCTR after, per LTORG/END
        self._pass1_addresses: dict[int, int] = {}

    def run(self) -> AssemblyResult:
        self.pass_number = 1
        self._pass1()
        self.pass_number = 2
        result = super().run()                  # pass 2: the usual loop, with full tables
        result.two_pass = True
        return result

    # ---- pass 1: addresses only ----

    def _pass1(self) -> None:
        """Assign all label and literal addresses without generating object code.

        One step is recorded per line, as in pass 2, so the trace and the GUI
        show LOCCTR walking through the program while SYMTAB fills up.
        """
        statements = self.statements
        locctr = 0
        body = statements
        if statements and statements[0].mnemonic == "START":
            locctr = _hex_or_zero(statements[0].operand)
            body = statements[1:]
            self._notes.append("pass 1: LOCCTR starts here; no object code is written in pass 1")
            self._record_step(statements[0], locctr, b"", records=[])
        for statement in body:
            address = locctr
            self._pass1_addresses[id(statement)] = address
            if statement.label:
                if self.symtab.define(statement.label, locctr) is None:
                    self._error(statement.line_number, f"duplicate label {statement.label}")
                else:
                    self._notes.append(f"pass 1: {statement.label} = {locctr:04X} added to SYMTAB")
            if statement.mnemonic in ("LTORG", "END"):
                items, locctr = place_pool(self.littab, locctr)
                self._pools.append((items, locctr))
                if items:
                    self._notes.append(f"literal pool placed at {address:06X} (pass 1: addresses only)")
                if statement.mnemonic == "END":
                    self._notes.append(self._pass1_summary())
                    self._record_step(statement, address, b"", records=[])
                    break
                self._record_step(statement, address, b"", records=[])
                continue
            literal = _literal_of(statement)
            if literal is not None:
                self.littab.use(literal, locctr, statement)
            size, _ = self.size_of(statement)
            locctr += size
            self._record_step(statement, address, b"", records=[])
        else:                                    # no END: the last pool still goes at the end, as in one-pass
            self._pools.append(place_pool(self.littab, locctr))
            if self.steps:
                self.steps[-1].notes.append(self._pass1_summary())
        # place_pool hands the literal references over; pass 2 needs none of them

    def _record_step(self, statement, address, code, records=None) -> None:
        super()._record_step(statement, address, code, records)
        if self.pass_number == 1:
            # literal uses are only counted in pass 1: no code waits for them yet
            step = self.steps[-1]
            step.literals = [replace(row, pending=[]) for row in step.literals]

    def _pass1_summary(self) -> str:
        return (f"pass 1 done: {len(self.symtab.rows())} labels and "
                f"{len(self.littab.rows())} literals known before any code is written")

    # ---- pass 2: changes to the one-pass loop ----

    def _prepare_statement(self, statement: Statement) -> None:
        """Use the address assigned to this line in pass 1."""
        self.locctr = self._pass1_addresses[id(statement)]

    def _define_label(self, statement: Statement) -> None:
        """Labels were all defined in pass 1 (duplicates reported there)."""

    def _assemble(self, statement: Statement) -> bytes:
        """Encode with complete tables; unresolved names are errors, not corrections."""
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


def assemble_file_two_pass(path: str, sic: bool = False) -> AssemblyResult:
    """Parse, machine-aware rearrange, and assemble a file in two passes."""
    rearranged = rearrange(parse_file(path), sic=sic)
    result = TwoPassAssembler(rearranged.statements, sic=sic).run()
    result.report = rearranged.report
    result.rearranged_source = rearranged_text(rearranged.statements)
    return result
