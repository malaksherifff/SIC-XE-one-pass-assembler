"""
encode() returns an EncodeResult. When `error` is set, `code` is empty: a
statement with an error produces no code (the main loop still advances LOCCTR
by statement_size, so later addresses stay right).
"""

from typing import NamedTuple

from model.optab import OPTAB, REGTAB, Instruction
from model.parser import Statement
from model.sizing import statement_size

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


def encode(statement: Statement, address: int, symtab, littab) -> EncodeResult:
    """Encode one statement located at `address`."""
    _, error = statement_size(statement)
    if error:
        return _fail(error)

    instruction = OPTAB.get(statement.mnemonic)
    if instruction is None:
        return _fail(f"{statement.mnemonic} is not an instruction")   # directives come later

    if instruction.format == 1:
        return _format1(instruction)
    if instruction.format == 2:
        return _format2(statement, instruction)
    if instruction.format == 5:
        return _format5(statement, instruction)
    return _fail(f"format {instruction.format} is not implemented yet")