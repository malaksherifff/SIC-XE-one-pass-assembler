"""SIC mode: assembles a program for the plain SIC machine (extra feature).

The specification's machine is SIC/XE, and its default mode stays exactly as
the specification says. With --sic (or the SIC switch in the GUI) the whole
file is assembled for plain SIC instead:

- every instruction is 3 bytes: opcode (8 bits), x (1 bit), address (15 bits),
- only the SIC instruction set (no formats 1, 2, 4, 5, 6; no #, @, + or &),
- addresses are direct, so there is no PC-relative range: any address from
  0000 to 7FFF can be reached (SIC memory is 32K),
- forward references, dummy zeros, corrections, literals, LTORG, records and
  the relocation mask work as in SIC/XE mode. A final address is the last
  4 hex digits of the instruction, so its mask is 00F.

This module only knows SIC. The assembler picks these functions instead of
the SIC/XE ones when it runs in SIC mode.
"""

from model.encoder import EncodeResult, _directive, _lookup
from model.operands import parse_memory_operand
from model.optab import DIRECTIVES, OPTAB
from model.parser import Statement
from model.sizing import _directive_size, literal_size

MAX_ADDRESS = 0x7FFF          # 15-bit address field
MASK_SIC = 0x00F              # the last 4 half-bytes: x bit + 15-bit address

# The SIC instruction set: every instruction is 3 bytes.
SIC_OPTAB: dict[str, int] = {
    "ADD": 0x18, "AND": 0x40, "COMP": 0x28, "DIV": 0x24,
    "J": 0x3C, "JEQ": 0x30, "JGT": 0x34, "JLT": 0x38, "JSUB": 0x48,
    "LDA": 0x00, "LDCH": 0x50, "LDL": 0x08, "LDX": 0x04,
    "MUL": 0x20, "OR": 0x44, "RD": 0xD8, "RSUB": 0x4C,
    "STA": 0x0C, "STCH": 0x54, "STL": 0x14, "STSW": 0xE8, "STX": 0x10,
    "SUB": 0x1C, "TD": 0xE0, "TIX": 0x2C, "WD": 0xDC,
}


def _fail(message: str) -> EncodeResult:
    return EncodeResult(b"", message)


def _not_sic(mnemonic: str) -> str | None:
    """Why a mnemonic is not a SIC instruction, or None if it is one."""
    if mnemonic[:1] in ("+", "&"):
        return f"prefix {mnemonic[0]} does not exist in SIC (only in SIC/XE)"
    if mnemonic in OPTAB:
        return f"{mnemonic} is a SIC/XE instruction, not available in SIC"
    return f"unknown instruction {mnemonic}"


def sic_statement_size(statement: Statement) -> tuple[int, str | None]:
    """Size in bytes of one statement in SIC mode, and an error message or None."""
    mnemonic = statement.mnemonic
    if mnemonic == "":
        return 0, "missing instruction"
    if mnemonic in DIRECTIVES:
        return _directive_size(mnemonic, statement.operand)
    if mnemonic in SIC_OPTAB:
        return 3, None
    # A SIC/XE instruction keeps its SIC/XE size, so later addresses do not jump.
    base = mnemonic.lstrip("+&")
    size = OPTAB[mnemonic].size if mnemonic in OPTAB else (3 if base in SIC_OPTAB else 0)
    return size, _not_sic(mnemonic)


def sic_encode(statement: Statement, address: int, symtab, littab) -> EncodeResult:
    """Encode one statement for SIC. Never changes a table."""
    _, error = sic_statement_size(statement)
    if error:
        return _fail(error)
    name = statement.mnemonic
    if name in DIRECTIVES:
        return _directive(statement, symtab, littab)      # WORD, BYTE: same as SIC/XE

    opcode = SIC_OPTAB[name]
    if statement.operand is None:
        if name != "RSUB":
            return _fail(f"missing operand for {name}")
        return EncodeResult(bytes([opcode, 0, 0]))

    operand, error = parse_memory_operand(statement.operand)
    if error:
        return _fail(error)
    if operand.mode != "simple":
        return _fail("# and @ do not exist in SIC (only in SIC/XE)")
    if operand.kind == "literal":
        _, literal_error = literal_size(operand.name)
        if literal_error:
            return _fail(literal_error)

    undefined = None
    if operand.kind == "number":
        value = operand.number                            # a direct address written as a number
    else:
        value, undefined = _lookup(operand, symtab, littab)
        if value is None:
            value = 0                                     # dummy zeros until the name is known
    if not 0 <= value <= MAX_ADDRESS:
        return _fail(f"SIC address {value:X} is above 7FFF (15 bits)")

    field = (0x8000 if operand.indexed else 0) | value    # x bit, then the 15-bit address
    relocatable = operand.kind != "number" and undefined is None
    return EncodeResult(bytes([opcode, field >> 8, field & 0xFF]), None, relocatable, undefined)


def sic_anatomy(statement: Statement, code: bytes, symbols: dict, literals: dict,
                pending: bool) -> dict:
    """The bit fields of one SIC instruction for the GUI: opcode, x, address."""
    from model.anatomy import _field, _target          # only the GUI needs this
    word = int.from_bytes(code, "big")
    opcode, x, value = word >> 16, (word >> 15) & 1, word & MAX_ADDRESS
    fields = [_field("opcode", 8, opcode, "opcode"), _field("x", 1, x, "flag"),
              _field("address", 15, value, "address")]
    name = None
    if statement.operand:
        _, name, _ = _target(statement.operand, symbols, literals)
    if name is None:
        text = (f"SIC: opcode {opcode:02X}, x = {x}, direct address {value:04X}."
                if statement.operand else "SIC: opcode only, address 0000.")
    elif pending:
        text = f"SIC: {name} is not known yet: dummy address 0000, patched by a correction record."
    else:
        text = (f"SIC: direct 15-bit address of {name} = {value:04X}"
                f"{' (x = 1: plus index register X)' if x else ''}. "
                "Holds an address, so its relocation bit is 1.")
    return {"kind": "sic", "format": None, "fields": fields, "explanation": text,
            "relocatable": name is not None and not pending}
