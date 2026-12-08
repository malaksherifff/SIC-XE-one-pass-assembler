"""The main loop: assembles the rearranged source in one pass (R4, R5, R8).

For every statement the loop works out its size, encodes it, keeps the symbol
and literal tables up to date and hands the object code to the ObjectWriter.
After each line it also stores a Step, a snapshot of the whole state, which the
trace file and the GUI both read.
"""

from dataclasses import dataclass, field

from model.encoder import encode
from model.literals import is_literal, place_pool
from model.optab import OPTAB
from model.parser import Statement, parse_file
from model.rearranger import rearrange, rearranged_text
from model.records import (MASK_FORMAT4, MASK_FORMAT6, MASK_NONE, MASK_WORD,
                           ObjectWriter)
from model.sic import MASK_SIC, MAX_ADDRESS, SIC_OPTAB, sic_encode, sic_statement_size
from model.sic_records import SicObjectWriter
from model.sizing import statement_size
from model.tables import LiteralTable, Reference, SymbolTable


@dataclass
class SymbolRow:
    name: str
    address: int | None
    defined: bool
    pending: list[int]          # addresses of the instructions still waiting for this name


@dataclass
class LiteralRow:
    text: str
    length: int
    address: int | None
    placed: bool
    pending: list[int]


@dataclass
class Step:
    """The state after one source line: one row of the trace, one frame of the GUI."""
    line_number: int
    address: int                # LOCCTR when the statement was assembled
    source: str                 # the line as written
    code: str                   # object code of this statement as hex ("" if none)
    notes: list[str]            # other events on this line: corrections, pool, errors
    symbols: list[SymbolRow]
    literals: list[LiteralRow]
    records: list[str]          # H and T records so far (open one marked); the whole file at END
    pass_number: int = 0        # two-pass mode: 1 or 2 (0: one-pass)


@dataclass
class AssemblyResult:
    program_name: str
    start_address: int
    program_length: int
    entry_address: int
    object_lines: list[str]     # the object file, one record per line
    steps: list[Step]
    errors: list[str]           # "line 12: message"
    report: list = field(default_factory=list)     # R1 report, filled in by assemble_file
    rearranged_source: str = ""
    sic: bool = False           # True when assembled in SIC mode (see sic.py)
    two_pass: bool = False      # True when assembled in two passes (see two_pass.py)


def mask_for(statement: Statement, relocatable: bool, sic: bool = False) -> int:
    """The relocation mask of one item (R6)."""
    if not relocatable:
        return MASK_NONE
    if statement.mnemonic == "WORD":
        return MASK_WORD
    if sic:
        return MASK_SIC                      # SIC: x bit + 15-bit address, last 4 digits
    if statement.mnemonic.startswith("+"):
        return MASK_FORMAT4
    if statement.mnemonic.startswith("&"):
        return MASK_FORMAT6
    return MASK_NONE


class Assembler:
    def __init__(self, statements: list[Statement], sic: bool = False) -> None:
        self.statements = statements
        self.sic = sic                          # SIC mode: SIC sizes, encoder and masks
        self.size_of = sic_statement_size if sic else statement_size
        self.encode = sic_encode if sic else encode
        self.instructions = SIC_OPTAB if sic else OPTAB
        self.symtab = SymbolTable()
        self.littab = LiteralTable()
        self.writer = ObjectWriter("", 0)       # replaced as soon as START is read
        self.start_address = 0
        self.locctr = 0
        self.first_instruction: int | None = None
        self.errors: list[str] = []
        self.steps: list[Step] = []
        self._notes: list[str] = []             # what happened on the current line
        self.pass_number = 0                    # two-pass mode sets 1, then 2

    # ---- the loop ----

    def run(self) -> AssemblyResult:
        statements = self.statements
        name = ""
        first = None
        body = statements
        if statements and statements[0].mnemonic == "START":
            first = statements[0]
            name = first.label or ""
            self.start_address = self._start_value(first)
            body = statements[1:]
        else:
            self._error(statements[0].line_number if statements else 0,
                        "the program must begin with START")
        self.locctr = self.start_address
        self.writer = (SicObjectWriter if self.sic else ObjectWriter)(name, self.start_address)
        if first is not None:
            self._record_step(first, self.start_address, b"")

        end_statement = None
        for statement in body:
            self._prepare_statement(statement)
            address = self.locctr
            self._define_label(statement)            # before the statement is assembled
            if statement.mnemonic == "END":
                end_statement = statement
                break                                # anything after END is ignored
            code = self._assemble(statement)
            self._record_step(statement, address, code)

        if end_statement is None:
            self._error(statements[-1].line_number if statements else 0, "missing END")
        end_address = self.locctr
        entry = self._finish(end_statement)
        length = self.locctr - self.start_address
        top = MAX_ADDRESS if self.sic else 0xFFFFF        # last address in memory (SIC: 32 KB, SIC/XE: 1 MB)
        if self.locctr - 1 > top:
            last = end_statement or (statements[-1] if statements else None)
            self._error(last.line_number if last else 0,
                        f"the program ends at {self.locctr - 1:X}, past the end of memory ({top:X})")
        lines = self.writer.finish(length, entry)
        if end_statement is not None:
            self._record_step(end_statement, end_address, self.end_pool, records=lines)
        return AssemblyResult(name, self.start_address, length, entry,
                              lines, self.steps, self.errors, sic=self.sic)

    # ---- one statement ----

    def _prepare_statement(self, statement: Statement) -> None:
        """Hook for modes that need to set LOCCTR before processing a line."""

    def _assemble(self, statement: Statement) -> bytes:
        """Assemble one statement at LOCCTR. Returns its object code (empty if none)."""
        mnemonic = statement.mnemonic
        if mnemonic == "START":
            self._error(statement.line_number, "START must be the first statement")
            return b""
        if mnemonic == "LTORG":
            return self._place_pool()                # the pool bytes are this line's code (R7)

        size, _ = self.size_of(statement)
        if mnemonic in self.instructions and self.first_instruction is None:
            self.first_instruction = self.locctr
        result = self.encode(statement, self.locctr, self.symtab, self.littab)
        if result.error:
            self._error(statement.line_number, result.error)
            self.locctr += size                      # no code, but the address still moves
            return b""
        if result.undefined is not None:             # forward reference: remember it
            if is_literal(result.undefined):
                self.littab.use(result.undefined, self.locctr, statement)
            else:
                self.symtab.use(result.undefined, self.locctr, statement)
        self.writer.add(self.locctr, result.code, mask_for(statement, result.relocatable, self.sic))
        self.locctr += size
        return result.code

    def _define_label(self, statement: Statement) -> None:
        label = statement.label
        if not label:
            return
        references = self.symtab.define(label, self.locctr)
        if references is None:
            self._error(statement.line_number, f"duplicate label {label}")
            return
        if references:                               # something is waiting for this label
            self.writer.flush()
            self._notes.append(f"{label} defined at {self.locctr:06X}: "
                               f"{len(references)} correction(s)")
            for reference in references:
                self._correct(reference)

    def _correct(self, reference: Reference) -> None:
        """Write one correction record: the whole instruction again, at its own address."""
        result = self.encode(reference.statement, reference.address, self.symtab, self.littab)
        if result.error:
            self._error(reference.statement.line_number,
                        f"{result.error} (correction not written)")
            return
        self.writer.correction(reference.address, result.code,
                               mask_for(reference.statement, result.relocatable, self.sic))

    # ---- literals and END ----

    def _place_pool(self) -> bytes:
        """At LTORG and END: write the pool, flush, then the literal corrections.
        Returns the pool bytes, shown as the object code of the LTORG/END line."""
        items, new_locctr = place_pool(self.littab, self.locctr)
        if not items:
            return b""
        self._notes.append(f"literal pool placed at {self.locctr:06X}")
        pool = b""
        for item in items:
            if item.data is not None:
                self.writer.add(item.address, item.data)
                pool += item.data
        self.locctr = new_locctr
        self.writer.flush()
        for item in items:                           # pool order, then reference order
            for reference in item.references:
                self._correct(reference)
        return pool

    def _finish(self, end_statement: Statement | None) -> int:
        """At END: pool, undefined symbols, entry point. Returns the entry address."""
        self.end_pool = self._place_pool()           # shown as the END line's code (R7)
        for name in self.symtab.undefined_names():
            for reference in self.symtab.get(name).references:
                self._error(reference.statement.line_number, f"undefined symbol {name}")
        operand = end_statement.operand if end_statement is not None else None
        if operand is not None:
            symbol = self.symtab.get(operand)
            if symbol is not None and symbol.defined:
                return symbol.address
            if self.sic and _is_hex(operand):          # SIC mode also accepts END 0000
                return int(operand, 16)
            self._error(end_statement.line_number,
                        f"END operand {operand} is not a defined label")
        if self.first_instruction is not None:
            return self.first_instruction
        return self.start_address

    # ---- helpers ----

    def _start_value(self, statement: Statement) -> int:
        if statement.operand is None:
            return 0
        try:
            return int(statement.operand, 16)        # START is written in hex
        except ValueError:
            self._error(statement.line_number, f"bad START address {statement.operand}")
            return 0

    def _error(self, line_number: int, message: str) -> None:
        self.errors.append(f"line {line_number}: {message}")
        self._notes.append(f"error: {message}")

    def _record_step(self, statement: Statement, address: int, code: bytes,
                     records: list[str] | None = None) -> None:
        symbols = [SymbolRow(s.name, s.address, s.defined, [r.address for r in s.references])
                   for s in self.symtab.rows()]
        literals = [LiteralRow(e.text, e.length, e.address, e.placed,
                               [r.address for r in e.references])
                    for e in self.littab.rows()]
        self.steps.append(Step(statement.line_number, address, statement.raw_line,
                               code.hex().upper(), self._notes, symbols, literals,
                               self.writer.snapshot() if records is None else records,
                               self.pass_number))
        self._notes = []


def _is_hex(text: str) -> bool:
    return text.isascii() and all(c in "0123456789ABCDEFabcdef" for c in text)


def assemble_file(path: str, sic: bool = False) -> AssemblyResult:
    """Parse, rearrange (R1) and assemble a source file (sic=True: SIC mode, see sic.py)."""
    rearranged = rearrange(parse_file(path), sic)
    result = Assembler(rearranged.statements, sic).run()
    result.report = rearranged.report
    result.rearranged_source = rearranged_text(rearranged.statements)
    return result