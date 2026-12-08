"""Turns an AssemblyResult into plain JSON-ready data for the GUI.

The web GUI never reads trace text: everything it shows comes from here, already
split into fields (statement parts, record fields, mask half-bytes, events,
instruction anatomy, links from correction records to the lines they patch).

    py -m controller.snapshot input\\TESTFW.txt > snapshot.json
"""

import json
import re
import sys
from pathlib import Path

from controller.controller import assemble
from controller.troubleshoot import explain
from model.anatomy import anatomy
from model.assembler import AssemblyResult, Step, assemble_file
from model.sic import SIC_OPTAB, sic_anatomy
from model.parser import parse_line

DEFINE_NOTE = re.compile(r"^(\S+) defined at ([0-9A-F]+): (\d+) correction")
BLOCKER = re.compile(r"^line (\d+) \((.*)\) would go out of range of (\S+)$")
ERROR_LINE = re.compile(r"^line (\d+): (.*)$")


def _statement(step: Step) -> dict:
    statement = parse_line(step.line_number, step.source)
    return {"label": statement.label or "", "mnemonic": statement.mnemonic,
            "operand": statement.operand or "", "comment": statement.comment or ""}


def _relocated_digits(mask: int, code_digits: int, sic: bool = False) -> list[int]:
    """Indexes (from the left) of the hex digits of the code the mask marks.

    SIC/XE: one mask bit per half-byte, counted from the end of the record.
    SIC: one mask bit per 3-byte word, from the left; the word's last 4 digits
    (x bit + 15-bit address) are the ones the loader changes.
    """
    if sic:
        return [6 * word + d for word in range(12) if mask & (0x800 >> word)
                for d in range(2, 6) if 6 * word + d < code_digits]
    return sorted(code_digits - 1 - bit for bit in range(12)
                  if mask >> bit & 1 and code_digits - 1 - bit >= 0)


def _records(texts: list[str], finished_before: int, address_to_step: dict,
             sic: bool = False) -> list[dict]:
    """Structured H, T and E records. `finished_before`: T records already
    finished at the previous step (the rest are new on this step)."""
    records, covered, t_count = [], [], 0
    for text in texts:
        is_open = text.endswith("(open)")
        text = text.removesuffix("(open)").strip()
        kind = text[0]
        if kind == "H":
            records.append({"type": "H", "name": text[1:7].rstrip(), "start": text[7:13],
                            "length": text[13:19], "text": text})
        elif kind == "E":
            records.append({"type": "E", "entry": text[1:7], "text": text, "new": True})
        else:
            start, length, mask, code = int(text[1:7], 16), int(text[7:9], 16), int(text[9:12], 16), text[12:]
            correction = any(a <= start < b for a, b in covered)
            covered.append((start, start + length))
            records.append({
                "type": "T", "start": text[1:7], "length": text[7:9], "mask": text[9:12],
                "code": code, "text": text, "open": is_open, "correction": correction,
                "new": not is_open and t_count >= finished_before,
                "relocated": _relocated_digits(mask, len(code), sic),
                "patches": address_to_step.get(start) if correction else None,
            })
            if not is_open:
                t_count += 1
    return records


def _own_error(result: AssemblyResult, line_number: int) -> str | None:
    for error in result.errors:
        match = ERROR_LINE.match(error)
        if (match and int(match.group(1)) == line_number
                and "correction not written" not in error and "undefined symbol" not in error):
            return match.group(2)
    return None


def _pass1_anatomy(result: AssemblyResult, index: int, error: str | None) -> dict:
    """What a pass 1 line does: no code, only LOCCTR and SYMTAB/LITTAB change."""
    step = result.steps[index]
    statement = parse_line(step.line_number, step.source)
    following = result.steps[index + 1] if index + 1 < len(result.steps) else None
    after = following.address if following is not None and following.pass_number == 1 else None
    parts = []
    if statement.mnemonic == "START":
        parts.append(f"Pass 1 begins: LOCCTR is set to {step.address:04X}. "
                     "Pass 1 only counts addresses; no object code is written until pass 2.")
    elif error:
        parts.append(f"Pass 1 found an error: {error}.")
    elif statement.label:
        parts.append(f"{statement.label} = {step.address:04X} goes into SYMTAB.")
    if (statement.operand or "").startswith("=") and not error:
        parts.append(f"The literal {statement.operand} goes into LITTAB; "
                     "it gets its address at the next LTORG or END.")
    if statement.mnemonic in ("LTORG", "END"):
        placed = [e.text for e in step.literals if e.placed and e.address is not None
                  and e.address >= step.address]
        if placed:
            parts.append(f"The literal pool gets its addresses here: {', '.join(placed)}.")
        if statement.mnemonic == "END":
            parts.append("Pass 1 is over: SYMTAB and LITTAB are complete, "
                         "so pass 2 can encode every line in one go.")
    elif statement.mnemonic != "START":
        size = None if after is None else after - step.address
        if size:
            later = ("Nothing is written: the space is only reserved."
                     if statement.mnemonic in ("RESW", "RESB") else "Its code is written in pass 2.")
            parts.append(f"The line takes {size} byte{'s' if size > 1 else ''}, so LOCCTR moves "
                         f"from {step.address:04X} to {after:04X}. {later}")
        elif size == 0:
            parts.append(f"The line takes no space: LOCCTR stays at {step.address:04X}.")
    return {"kind": "pass1", "format": None, "fields": [], "explanation": " ".join(parts)}


def build_snapshot(result: AssemblyResult, source_path: str) -> dict:
    address_to_step = {}
    for index, step in enumerate(result.steps):
        if step.code:
            address_to_step.setdefault(step.address, index)

    steps, finished_before, pass_start = [], 0, 0
    for index, step in enumerate(result.steps):
        if index and step.pass_number != result.steps[index - 1].pass_number:
            pass_start = index                   # two-pass: lines are numbered again in pass 2
        statement = parse_line(step.line_number, step.source)
        symbols = {s.name: s.address if s.defined else None for s in step.symbols}
        literals = {e.text: e.address if e.placed else None for e in step.literals}
        waiting = [s.name for s in step.symbols if step.address in s.pending] + \
                  [e.text for e in step.literals if step.address in e.pending]
        forward = bool(step.code) and bool(waiting)
        error = _own_error(result, step.line_number)

        events = []
        if forward:
            events.append({"type": "forward", "name": waiting[0]})
        for note in step.notes:
            match = DEFINE_NOTE.match(note)
            if match:
                events.append({"type": "resolve", "name": match.group(1),
                               "count": int(match.group(3))})
            elif note.startswith("literal pool placed"):
                events.append({"type": "pool", "names": [e.text for e in step.literals
                                                         if e.address is not None
                                                         and e.address >= step.address]})
            elif note.startswith("error: "):
                events.append({"type": "error", "text": note.removeprefix("error: ")})

        records = _records(step.records, finished_before, address_to_step, result.sic)
        finished_before = sum(1 for r in records if r["type"] == "T" and not r["open"])
        steps.append({
            "index": index, "line": index - pass_start + 1, "sourceLine": step.line_number,
            "pass": step.pass_number or None,
            "address": f"{step.address:04X}", "statement": _statement(step),
            "code": step.code, "forward": forward, "error": error, "events": events,
            "notes": step.notes,
            "symbols": [{"name": s.name, "address": None if s.address is None else f"{s.address:04X}",
                         "defined": s.defined, "pending": [f"{a:04X}" for a in s.pending]}
                        for s in step.symbols],
            "literals": [{"text": e.text, "length": e.length,
                          "address": None if e.address is None else f"{e.address:04X}",
                          "placed": e.placed, "pending": [f"{a:04X}" for a in e.pending]}
                         for e in step.literals],
            "records": records,
            "anatomy": _pass1_anatomy(result, index, error) if step.pass_number == 1 else (sic_anatomy(statement, bytes.fromhex(step.code), symbols, literals, forward)
                        if result.sic and statement.mnemonic in SIC_OPTAB and step.code and not error
                        else anatomy(statement, step.address, bytes.fromhex(step.code),
                                     symbols, literals, forward, error)),
        })

    report = []
    for row in result.report:
        blocker = BLOCKER.match(row.reason) if not row.moved else None
        report.append({"label": row.label, "line": row.line_number, "moved": row.moved,
                       "reason": "" if row.moved else row.reason,
                       "blockerLine": int(blocker.group(1)) if blocker else None,
                       "blockerText": blocker.group(2) if blocker else None})

    errors = []
    for error in result.errors:
        match = ERROR_LINE.match(error)
        line = int(match.group(1)) if match else None
        step = next((s["index"] for s in steps if s["sourceLine"] == line and s["pass"] != 1),
                    next((s["index"] for s in steps if s["sourceLine"] == line), None))
        message = match.group(2) if match else error
        errors.append({"line": steps[step]["line"] if step is not None else line,   # as in the Source panel
                       "sourceLine": line, "message": message, "step": step, "help": explain(message)})

    errors.sort(key=lambda e: e["line"] or 0)          # in line order, as on the console
    original = Path(source_path).read_text(encoding="utf-8-sig").splitlines()
    return {
        "file": Path(source_path).name,
        "mode": ("sictwopass" if result.sic else "twopass") if result.two_pass else (
            "sic" if result.sic else "sicxe"),
        "program": {"name": result.program_name, "start": f"{result.start_address:06X}",
                    "length": f"{result.program_length:06X}", "entry": f"{result.entry_address:06X}"},
        "steps": steps,
        # two-pass: index of the first pass 2 step (steps before it are pass 1); 0 otherwise
        "pass2Start": next((s["index"] for s in steps if s["pass"] == 2), 0),
        "objectProgram": result.object_lines,
        "errors": errors,
        "report": report,
        "originalSource": original,
        "rearrangedSource": result.rearranged_source.splitlines(),
    }


def snapshot_file(source_path: str, sic: bool = False, two_pass: bool = False) -> dict:
    return build_snapshot(assemble(source_path, sic, two_pass), source_path)


if __name__ == "__main__":
    print(json.dumps(snapshot_file(sys.argv[1]), indent=1))
