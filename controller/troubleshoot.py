"""Error troubleshooter for the GUI: explains an assembler error message.

explain(message) matches the message against a table of known errors and
returns which requirement of the spec it comes from, why it is an error and
how to fix the line. It only reads the message text; the assembler itself is
not changed.

    >>> explain("ADDK constant must be 0 to 255, got 300")["rule"]
    'R8 · Format 5'
"""

import re

# (pattern, rule, title, why, fix). The fix may use the pattern's named groups.
RULES = [
    (r"unknown instruction (?P<name>\S+)",
     "R8 · OPTAB", "Unknown instruction",
     "The mnemonic is not in the opcode table: the standard SIC/XE table without SIO, HIO "
     "and TIO, plus ADDK and SUBK.",
     "Check the spelling of {name}, or use a supported instruction."),
    (r"duplicate label (?P<name>\S+)",
     "R2 / R8 · SYMTAB", "Duplicate label",
     "Each label can be defined once. The first definition keeps its address; this one is "
     "an error.",
     "Rename one of the two {name} labels."),
    (r"prefix (?P<prefix>[+&]) is not allowed on (?P<name>\S+)",
     "R8 · Section 3", "Prefix on the wrong format",
     "+ (format 4) and & (format 6) only exist for format 3 instructions. A prefix on a "
     "format 1, 2 or 5 instruction is an error.",
     "Remove the {prefix} from {name}."),
    (r"format 3 displacement (?P<disp>-?\d+) is out of range.*\(correction not written\)",
     "R4.4 · R8", "Correction out of range",
     "When the symbol was finally defined, the PC-relative displacement {disp} did not fit "
     "in 12 bits (−2048 to 2047). R4 says: report an error and write no correction, so the "
     "dummy zeros stay.",
     "Use format 4 (+) for this instruction, or define the symbol closer to it. For a "
     "literal, add an LTORG before the large RESB/RESW so the pool is placed nearer."),
    (r"format 3 constant (?P<value>-?\d+) is out of range",
     "R8 · Format 3", "Constant out of range",
     "A number in format 3 (like #5) goes straight into the 12-bit field with b = p = 0, "
     "so it must be 0 to 4095. Here it is {value}.",
     "Use format 4 (+) for a larger constant, for example +LDA #{value}."),
    (r"format 3 displacement (?P<disp>-?\d+) is out of range",
     "R8 · Format 3", "Displacement out of range",
     "Format 3 is PC-relative: disp = target − PC must fit in 12 bits, −2048 to 2047. "
     "Here it is {disp}.",
     "Use format 4 (+), which has a 20-bit address, or move the data closer."),
    (r"format 6 address (?P<addr>[0-9A-F]+) is above FFFF.*\(correction not written\)",
     "R4.4 · Format 6", "Format 6 correction above FFFF",
     "Format 6 holds a 16-bit address (0000–FFFF). When the symbol was defined its address "
     "was {addr}, so the correction cannot be written.",
     "Use format 4 (+) for addresses above FFFF."),
    (r"format 6 address (?P<addr>[0-9A-F]+) is above FFFF",
     "R8 · Format 6", "Format 6 address above FFFF",
     "Format 6 holds a 16-bit address, so it can only reach 0000–FFFF. The target is at {addr}.",
     "Use format 4 (+) for addresses above FFFF."),
    (r"format 6 cannot use ,X, # or @",
     "R8 · Format 6", "Format 6 addressing",
     "Format 6 has n = i = 0 and no x bit, so there is no indexed (,X), immediate (#) or "
     "indirect (@) addressing.",
     "Remove ,X / # / @, or use format 3 or 4 instead of &."),
    (r"(?P<name>ADDK|SUBK) constant must be 0 to 255, got (?P<value>-?\d+)",
     "R8 · Format 5", "Format 5 constant out of range",
     "The constant is the third byte of the instruction, so it must be 0 to 255. Got {value}.",
     "Use a constant from 0 to 255 (split a bigger value into several {name})."),
    (r"register (?P<reg>\S+) is not allowed in (?P<name>\S+)",
     "R8 · Format 5", "Format 5 register",
     "ADDK and SUBK accept only A, X, L, B, S or T.",
     "Replace {reg} with one of A, X, L, B, S, T."),
    (r"(?P<name>ADDK|SUBK) needs a register and a constant",
     "R8 · Format 5", "Format 5 operand",
     "Format 5 is written as {name} r,n: a register, a comma and a constant.",
     "Write it like ADDK X,5."),
    (r"odd number of hex digits in (?P<text>.+)",
     "R8 · BYTE / literals", "Odd number of hex digits",
     "X'...' is read two hex digits per byte, so it needs an even number of digits.",
     "Add a leading 0, e.g. X'0ABC' instead of X'ABC'."),
    (r"bad hex digit in (?P<text>.+)",
     "R8 · BYTE / literals", "Bad hex digit",
     "X'...' may only contain 0–9 and A–F.",
     "Fix the digits in {text}."),
    (r"undefined symbol (?P<name>\S+)",
     "R4.5 · R8", "Undefined symbol at END",
     "{name} was used but never defined as a label. At END every symbol still undefined is "
     "an error, and its dummy zeros are never corrected.",
     "Define {name} as a label, or fix the spelling of the operand."),
    (r"END operand (?P<name>\S+) is not a defined label",
     "R1.4", "Bad entry point",
     "The END operand gives the entry point in the E record, so it must be a defined label.",
     "Use the label of the first instruction to run, e.g. END FIRST."),
    (r"bad operand for (?P<name>RESW|RESB|WORD)(?:: (?P<text>.*))?",
     "R8 · Directives", "Bad operand",
     "{name} needs a decimal number (WORD can also hold a label).",
     "Write a decimal number, e.g. {name} 1."),
    (r"missing operand for (?P<name>\S+)",
     "R8", "Missing operand",
     "{name} needs an operand.",
     "Add the operand after {name}."),
    (r"a literal cannot be used with # or @",
     "R5 · R8", "Literal with # or @",
     "A literal (=C'..' / =X'..') already stands for an address in the pool; it cannot be "
     "immediate or indirect.",
     "Remove the # or @ before the literal."),
    (r"format 4 address .* does not fit in 20 bits",
     "R8 · Format 4", "Format 4 address too big",
     "Format 4 holds a 20-bit address, 00000–FFFFF.",
     "Use a smaller address or constant."),
    (r"WORD value .* does not fit in 3 bytes",
     "R8 · WORD", "WORD value too big",
     "WORD is 3 bytes (24 bits): −8388608 to 16777215.",
     "Use a smaller value."),
    (r"START must be the first statement|the program must begin with START|bad START address",
     "R1.1", "START",
     "START must be the first statement, with a hexadecimal start address.",
     "Put START (with a hex address) on the first line."),
    (r"missing END",
     "R1.1", "Missing END",
     "END must be the last statement; it also places the last literal pool.",
     "Add an END line at the end of the program."),
    (r"bad register|needs (exactly one register|two registers)|SVC needs",
     "R8 · Format 2", "Format 2 operand",
     "Format 2 instructions take register names (A, X, L, B, S, T, F, PC, SW).",
     "Check the register names and the number of registers."),
    (r"bad operand|bad constant|bad literal|empty constant|only ASCII",
     "R8", "Bad operand",
     "The operand could not be read.",
     "Check the operand against the source layout in TESTFW.txt."),
    (r"the program ends at (?P<end>[0-9A-F]+), past the end of memory \((?P<top>[0-9A-F]+)\)",
     "Memory", "Program too large",
     "The last byte would be at {end}, but memory ends at {top}.",
     "Use a lower START address or smaller RESB / RESW reservations."),
    (r"SIC address (?P<addr>[0-9A-F]+) is above 7FFF",
     "SIC mode", "Address above 15 bits",
     "A SIC instruction has a 15-bit address field, so it can reach 0000 to 7FFF only; this one needs {addr}.",
     "Move the data closer, make reservations smaller, or assemble as SIC/XE (format 4 reaches 1 MB)."),
    (r"# and @ do not exist in SIC|prefix (?P<prefix>\S+) does not exist in SIC",
     "SIC mode", "SIC/XE syntax",
     "Plain SIC has only direct addressing (with optional ,X): no immediate #, indirect @, format 4 + or format 6 &.",
     "Remove the prefix, or switch to SIC/XE to assemble this program."),
    (r"(?P<name>\S+) is a SIC/XE instruction, not available in SIC",
     "SIC mode", "SIC/XE-only instruction",
     "{name} was added in SIC/XE; plain SIC has only the 3-byte instructions (LDA, STA, COMP, J, JSUB, TIX ...).",
     "Rewrite it with SIC instructions, or switch to SIC/XE."),
]

_COMPILED = [(re.compile(pattern, re.IGNORECASE), rest) for pattern, *rest in RULES]


def explain(message: str) -> dict:
    """Returns {rule, title, why, fix} for an error message (a general answer if unknown)."""
    for pattern, (rule, title, why, fix) in _COMPILED:
        match = pattern.search(message)
        if match:
            values = {k: (v or "") for k, v in match.groupdict().items()}
            return {"rule": rule, "title": title,
                    "why": why.format(**values), "fix": fix.format(**values)}
    return {"rule": "R8", "title": "Error", "why": message,
            "fix": "Check the line against the source layout in TESTFW.txt."}
