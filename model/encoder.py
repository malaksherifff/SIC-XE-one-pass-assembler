"""
encode() returns an EncodeResult. When `error` is set, `code` is empty: a
statement with an error produces no code (the main loop still advances LOCCTR
by statement_size, so later addresses stay right).
"""

from typing import NamedTuple

from model.operands import MemoryOperand, parse_memory_operand
from model.optab import DIRECTIVES, OPTAB, REGTAB, Instruction
from model.parser import Statement
from model.sizing import constant_bytes, literal_size, statement_size

# Format 2 instructions by operand shape.
ONE_REGISTER = {"CLEAR", "TIXR"}         # r1 only, r2 = 0

FORMAT5_REGISTERS = {"A", "X", "L", "B", "S", "T"}


class EncodeResult(NamedTuple):
    code: bytes                       # empty when there is an error
    error: str | None = None
    relocatable: bool = False         # True only when the item holds a final address
    undefined: str | None = None      # name of the undefined symbol or literal, if any


def _fail(message: str) -> EncodeResult:
    return EncodeResult(b"", message)


def _to_int(text: str) -> int | None:
    """"5" -> 5, "-3" -> -3, anything else -> None."""
    body = text[1:] if text[:1] == "-" else text
    return int(text) if body.isascii() and body.isdigit() else None


def _register(text: str) -> int | None:
    return REGTAB.get(text.upper())


def _format1(instruction: Instruction) -> EncodeResult:
    return EncodeResult(bytes([instruction.opcode]))


def _format2(statement: Statement, instruction: Instruction) -> EncodeResult:
    name = statement.mnemonic
    if statement.operand is None:
        return _fail(f"missing operand for {name}")
    parts = statement.operand.split(",")


    if name == "SVC":                                  # SVC n
        number = _to_int(parts[0]) if len(parts) == 1 else None
        if number is None or not 0 <= number <= 15:
            return _fail("SVC needs a number from 0 to 15")
        r1, r2 = number, 0
    elif name in ONE_REGISTER:                           # CLEAR r1
        if len(parts) != 1:
            return _fail(f"{name} needs exactly one register")
        r1, r2 = _register(parts[0]), 0
        if r1 is None:
            return _fail(f"bad register {parts[0]}")
    else:                                                # ADDR r1,r2 and friends
        if len(parts) != 2:
            return _fail(f"{name} needs two registers")
        r1, r2 = _register(parts[0]), _register(parts[1])
        if r1 is None or r2 is None:
            return _fail(f"bad register in {statement.operand}")

    return EncodeResult(bytes([instruction.opcode, (r1 << 4) | r2]))


def _format5(statement: Statement, instruction: Instruction) -> EncodeResult:
    name = statement.mnemonic
    if statement.operand is None:
        return _fail(f"missing operand for {name}")
    parts = statement.operand.split(",")
    if len(parts) != 2:
        return _fail(f"{name} needs a register and a constant")
    register = parts[0].upper()
    if register not in FORMAT5_REGISTERS:
        return _fail(f"register {parts[0]} is not allowed in {name} (use A, X, L, B, S or T)")
    constant = _to_int(parts[1])
    if constant is None:
        return _fail(f"bad constant {parts[1]}")
    if not 0 <= constant <= 255:
        return _fail(f"{name} constant must be 0 to 255, got {constant}")
    return EncodeResult(bytes([instruction.opcode, REGTAB[register] << 4, constant]))

def _lookup(operand: MemoryOperand, symtab, littab) -> tuple[int | None, str | None]:
    """Read-only lookup of a label or literal.

    Returns (address, None) when the address is final, or (None, name) when it
    is not known yet. It never changes a table, so encoding the same statement
    again later (for a correction) is always safe.
    """
    if operand.kind == "literal":
        entry = littab.get(operand.name)
        if entry is not None and entry.placed:
            return entry.address, None
        return None, operand.name
    symbol = symtab.get(operand.name)
    if symbol is not None and symbol.defined:
        return symbol.address, None
    return None, operand.name


def _memory_instruction(statement: Statement, instruction: Instruction, address: int,
                        symtab, littab) -> EncodeResult:
    """Formats 3, 4 and 6."""
    name, fmt = statement.mnemonic, instruction.format

    # RSUB is the only one without an operand: n = i = 1, everything else 0.
    if statement.operand is None:
        if name.lstrip("+&") != "RSUB":
            return _fail(f"missing operand for {name}")
        if fmt == 6:
            return EncodeResult(bytes([instruction.opcode, 0, 0]))
        first = instruction.opcode | 0b11
        return EncodeResult(bytes([first, 0, 0]) if fmt == 3 else bytes([first, 0x10, 0, 0]))

    operand, error = parse_memory_operand(statement.operand)
    if error:
        return _fail(error)
    if fmt == 6 and (operand.indexed or operand.mode != "simple"):
        return _fail("format 6 cannot use ,X, # or @")

    # Find the value that goes into the address field.
    undefined = None
    if operand.kind == "number":
        value = operand.number
    else:
        if operand.kind == "literal":
            _, literal_error = literal_size(operand.name)
            if literal_error:
                return _fail(literal_error)
        value, undefined = _lookup(operand, symtab, littab)
        if value is None:
            value = 0                    # dummy zeros until the name is known

    n, i = {"simple": (1, 1), "immediate": (0, 1), "indirect": (1, 0)}[operand.mode]
    x = 1 if operand.indexed else 0
    first = instruction.opcode | (n << 1) | i
    # Only a label or literal whose address is final needs relocation.
    relocatable = operand.kind != "number" and undefined is None

    if fmt == 6:
        if not 0 <= value <= 0xFFFF:
            return _fail(f"format 6 address {value:X} is above FFFF")
        return EncodeResult(bytes([instruction.opcode]) + value.to_bytes(2, "big"),
                            None, relocatable, undefined)

    if fmt == 4:
        if not 0 <= value <= 0xFFFFF:
            return _fail(f"format 4 address {value} does not fit in 20 bits")
        flags = (x << 3) | 1                                  # x b p e = x 0 0 1
        return EncodeResult(bytes([first, (flags << 4) | (value >> 16),
                                   (value >> 8) & 0xFF, value & 0xFF]),
                            None, relocatable, undefined)

    # Format 3. A number is used as it is (b = p = 0), so its 12 bits are an
    # unsigned value 0 to 4095 (#4095 is FFF). A label or literal is
    # PC-relative (p = 1), also while it is still unknown (dummy zeros).
    if operand.kind == "number":
        if not 0 <= value <= 4095:
            return _fail(f"format 3 constant {value} is out of range (0 to 4095)")
        disp, p = value, 0
    elif undefined is not None:
        disp, p = 0, 1
    else:
        disp, p = value - (address + 3), 1
    if p == 1 and not -2048 <= disp <= 2047:
        return _fail(f"format 3 displacement {disp} is out of range (-2048 to 2047)")
    disp &= 0xFFF                                             # 12-bit two's complement
    flags = (x << 3) | (p << 1)                               # x b p e = x 0 p 0
    return EncodeResult(bytes([first, (flags << 4) | (disp >> 8), disp & 0xFF]),
                        None, False, undefined)


def _directive(statement: Statement, symtab, littab) -> EncodeResult:
    name = statement.mnemonic
    if name == "BYTE":                    # statement_size already checked the constant
        return EncodeResult(constant_bytes(statement.operand))
    if name != "WORD":                    # START, END, LTORG, RESW, RESB: no object code
        return EncodeResult(b"")

    operand, error = parse_memory_operand(statement.operand)
    if error:
        return _fail(error)
    if operand.mode != "simple" or operand.indexed or operand.kind == "literal":
        return _fail(f"bad operand for WORD: {statement.operand}")
    if operand.kind == "number":
        if not -(1 << 23) <= operand.number < (1 << 24):
            return _fail(f"WORD value {operand.number} does not fit in 3 bytes")
        return EncodeResult((operand.number & 0xFFFFFF).to_bytes(3, "big"))
    value, undefined = _lookup(operand, symtab, littab)
    if undefined is not None:
        return EncodeResult(bytes(3), None, False, undefined)       # 000000 for now
    return EncodeResult(value.to_bytes(3, "big"), None, True, None)  # final address

def encode(statement: Statement, address: int, symtab, littab) -> EncodeResult:
    """Encode one statement located at `address`. Never changes a table."""
    _, error = statement_size(statement)
    if error:
        return _fail(error)

    name = statement.mnemonic
    if name in DIRECTIVES:
        return _directive(statement, symtab, littab)

    instruction = OPTAB[name]             # statement_size ruled out unknown names
    if instruction.format == 1:
        return _format1(instruction)
    if instruction.format == 2:
        return _format2(statement, instruction)
    if instruction.format == 5:
        return _format5(statement, instruction)
    return _memory_instruction(statement, instruction, address, symtab, littab)