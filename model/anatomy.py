"""Instruction anatomy: splits a statement's object code into labelled bit fields.

Used by the GUI to show how each line was encoded. It only READS the object
code the assembler already produced (it never encodes anything itself), and
adds a one-line explanation of where the value came from.

anatomy(statement, address, code, symbols, literals, pending) returns a dict:
    kind:        "format1" .. "format6", "word", "byte", "directive", "error", "none"
    format:      1..6 or None
    relocatable: True when the code holds a final address (format 4, 6 or WORD)
    fields:      [{name, bits, value, hex, role}]   (empty when there is no code)
    explanation: one sentence
"""

from model.operands import parse_memory_operand
from model.optab import OPTAB, REGTAB
from model.parser import Statement

REGISTER_NAMES = {number: name for name, number in REGTAB.items()}


def _bits(value: int, width: int) -> str:
    return format(value, f"0{width}b")


def _field(name: str, width: int, value: int, role: str) -> dict:
    return {"name": name, "bits": width, "value": _bits(value, width),
            "hex": format(value, f"0{(width + 3) // 4}X"), "role": role}


def _target(operand_text, symbols: dict, literals: dict):
    """(name, address or None) of the label or literal an operand refers to."""
    operand, error = parse_memory_operand(operand_text)
    if error or operand is None or operand.kind == "number":
        return operand, None, None
    table = literals if operand.kind == "literal" else symbols
    return operand, operand.name, table.get(operand.name)


def anatomy(statement: Statement, address: int, code: bytes, symbols: dict,
            literals: dict, pending: bool, error: str | None = None) -> dict:
    """symbols / literals: name -> address (None while undefined / not placed).
    pending: True when this line was written with dummy zeros (forward reference)."""
    mnemonic = statement.mnemonic
    if error:
        return {"kind": "error", "format": None, "fields": [],
                "explanation": f"{error}. No code is generated; LOCCTR still advances."}

    if mnemonic in ("START", "END", "LTORG", "RESW", "RESB", "") or not code:
        return {"kind": "directive", "format": None, "fields": [],
                "explanation": _directive_text(statement, address)}

    if mnemonic == "BYTE":
        return {"kind": "byte", "format": None,
                "fields": [_field(f"byte {i}", 8, b, "constant") for i, b in enumerate(code)],
                "explanation": f"{statement.operand}: {len(code)} byte(s) of data, copied as is."}

    if mnemonic == "WORD":
        value = int.from_bytes(code, "big")
        _, name, target = _target(statement.operand, symbols, literals)
        if name is None:
            text = f"Decimal constant {statement.operand} stored in 3 bytes."
        elif pending:
            text = f"{name} is not defined yet: written as 000000 and patched by a correction record."
        else:
            text = f"Address of {name} = {target:06X}, needs relocation (mask 03F)."
        return {"kind": "word", "format": None,
                "fields": [_field("value", 24, value, "address" if name else "constant")],
                "explanation": text, "relocatable": name is not None and not pending}

    instruction = OPTAB.get(mnemonic)
    if instruction is None:
        return {"kind": "none", "format": None, "fields": [], "explanation": ""}
    fmt = instruction.format
    word = int.from_bytes(code, "big")
    reader = {1: _format1, 2: _format2, 3: _format3, 4: _format4, 5: _format5, 6: _format6}[fmt]
    fields, explanation = reader(statement, address, word, symbols, literals, pending)
    _, name, _ = _target(statement.operand, symbols, literals) if statement.operand else (None, None, None)
    return {"kind": f"format{fmt}", "format": fmt, "fields": fields, "explanation": explanation,
            "relocatable": fmt in (4, 6) and name is not None and not pending}


# ---- data and directives ----

def _directive_text(statement: Statement, address: int) -> str:
    m, operand = statement.mnemonic, statement.operand
    if m == "START":
        return f"Program {statement.label or ''} starts at {address:04X}: LOCCTR is set to it."
    if m == "END":
        return (f"End of program; entry point is {operand}." if operand
                else "End of program; entry point is the first instruction.")
    if m == "LTORG":
        return "Places every waiting literal here, then writes their correction records."
    if m == "RESW":
        return f"Reserves {operand} word(s) = {3 * int(operand)} bytes. No object code; the T record is cut."
    if m == "RESB":
        return f"Reserves {operand} byte(s). No object code; the T record is cut."
    return "No object code."


# ---- formats ----

def _format1(statement, address, word, symbols, literals, pending):
    return ([_field("opcode", 8, word, "opcode")],
            f"{statement.mnemonic}: the opcode alone, 1 byte.")


def _format2(statement, address, word, symbols, literals, pending):
    opcode, r1, r2 = word >> 8, (word >> 4) & 0xF, word & 0xF
    if statement.mnemonic == "SVC":
        text = f"SVC {r1}: the number goes in r1."
    else:
        names = [REGISTER_NAMES.get(r1, str(r1))]
        if statement.mnemonic not in ("CLEAR", "TIXR"):
            names.append(REGISTER_NAMES.get(r2, str(r2)))
        text = "Registers " + ", ".join(f"{n} = {REGTAB.get(n, '?')}" for n in names) + "."
    return ([_field("opcode", 8, opcode, "opcode"), _field("r1", 4, r1, "register"),
             _field("r2", 4, r2, "register")], text)


def _flags(word, shift):
    """n i x b p e fields from a format 3/4 word (shift = bits below e)."""
    bits = (word >> shift) & 0b111111
    return [_field(name, 1, (bits >> (5 - k)) & 1, "flag") for k, name in enumerate("nixbpe")]


def _mode_text(operand) -> str:
    if operand is None:
        return ""
    mode = {"simple": "simple (n=1 i=1)", "immediate": "immediate (n=0 i=1)",
            "indirect": "indirect (n=1 i=0)"}[operand.mode]
    return mode + (", indexed (x=1)" if operand.indexed else "")


def _format3(statement, address, word, symbols, literals, pending):
    opcode, disp = (word >> 18) << 2, word & 0xFFF
    fields = [_field("opcode", 6, opcode >> 2, "opcode")] + _flags(word, 12) + \
             [_field("disp", 12, disp, "displacement")]
    fields[0]["hex"] = f"{opcode:02X}"
    if statement.operand is None:
        return fields, f"{statement.mnemonic}: no operand, n=1 i=1, displacement 0."
    operand, name, target = _target(statement.operand, symbols, literals)
    mode = _mode_text(operand)
    if operand is not None and operand.kind == "number":
        return fields, f"{mode}: the value {operand.number} goes in disp as is (p=0)."
    if pending:
        return fields, (f"{name} is not known yet: dummy displacement 000 with p=1, "
                        f"patched by a correction record.")
    pc = address + 3
    real = target - pc
    return fields, (f"{mode}, PC-relative: disp = {name} − PC = {target:04X} − {pc:04X} = "
                    f"{real:+d} → {disp:03X}.")


def _format4(statement, address, word, symbols, literals, pending):
    opcode, value = (word >> 26) << 2, word & 0xFFFFF
    fields = [_field("opcode", 6, opcode >> 2, "opcode")] + _flags(word, 20) + \
             [_field("address", 20, value, "address")]
    fields[0]["hex"] = f"{opcode:02X}"
    operand, name, target = _target(statement.operand, symbols, literals)
    if operand is not None and operand.kind == "number":
        return fields, f"{_mode_text(operand)}: constant {operand.number} in the 20-bit field, no relocation."
    if pending:
        return fields, f"{name} is not known yet: dummy address 00000 (e=1), patched later."
    return fields, (f"{_mode_text(operand)}, e=1: address of {name} = {value:05X}, "
                    f"needs relocation (mask 01F).")


def _format5(statement, address, word, symbols, literals, pending):
    opcode, register, zero, constant = word >> 16, (word >> 12) & 0xF, (word >> 8) & 0xF, word & 0xFF
    name = REGISTER_NAMES.get(register, str(register))
    return ([_field("opcode", 8, opcode, "opcode"), _field("reg", 4, register, "register"),
             _field("0000", 4, zero, "zero"), _field("const", 8, constant, "constant")],
            f"{statement.mnemonic}: register {name} = {register}, constant {constant} in the last byte.")


def _format6(statement, address, word, symbols, literals, pending):
    opcode, value = (word >> 18) << 2, word & 0xFFFF
    fields = [_field("opcode", 6, opcode >> 2, "opcode"), _field("n", 1, 0, "flag"),
              _field("i", 1, 0, "flag"), _field("address", 16, value, "address")]
    fields[0]["hex"] = f"{opcode:02X}"
    _, name, _ = _target(statement.operand, symbols, literals)
    if pending:
        return fields, f"n=i=0 marks format 6. {name} is not known yet: dummy address 0000, patched later."
    return fields, (f"n=i=0 marks format 6: direct 16-bit address of {name} = {value:04X}, "
                    f"needs relocation (mask 00F).")
