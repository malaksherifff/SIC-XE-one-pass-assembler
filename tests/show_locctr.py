"""Try-out script: prints the address of every line of a source file.

Run from the project folder:   py show_locctr.py
Optional: py show_locctr.py input\\OTHER_FILE.txt
"""

import sys

from model.parser import parse_file
from model.locctr import compute_locctr

path = sys.argv[1] if len(sys.argv) > 1 else "input/TEST_CUSTOM.txt"
result = compute_locctr(parse_file(path))

print(f"program {result.program_name}  start {result.start_address:04X}  "
      f"length {result.program_length:X}")
print("errors:", result.errors if result.errors else "none")
print()
print("ADDR  SIZE  LINE")
for line in result.lines:
    s = line.statement
    print(f"{line.address:04X}  {line.size:>4}  {s.label or '':8}{s.mnemonic:8}{s.operand or ''}")
for lit in result.literals:
    print(f"{lit.address:04X}  {lit.size:>4}  (literal) {lit.text}")
print()
print("SYMBOL TABLE")
for name, address in result.symbols.items():
    print(f"  {name:8}{address:04X}")
