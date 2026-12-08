"""Command line entry point.

    py main.py                                opens the GUI
    py main.py --gui input\\TESTFW.txt        opens the GUI with this file
    py main.py input\\TESTFW.txt              writes the three files to output\\
    py main.py input\\TESTFW.txt -o results   writes them to results\\

Errors are printed on the console with their line numbers (R8); they are also
listed in the trace file.
"""

import argparse
import sys

from controller.controller import assemble_to_files
from model.trace import error_texts


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="SIC/XE and SIC assembler")
    parser.add_argument("source", nargs="?",
                        help="assembly source file, e.g. input\\TESTFW.txt (none: open the GUI)")
    parser.add_argument("-o", "--output", default="output",
                        help="folder for the output files (default: output)")
    parser.add_argument("--gui", action="store_true", help="open the graphical interface")
    parser.add_argument("--sic", action="store_true",
                        help="assemble for plain SIC instead of SIC/XE")
    parser.add_argument("--two-pass", action="store_true",
                        help="use two passes (combine with --sic for plain SIC)")
    args = parser.parse_args(argv)

    if args.gui or args.source is None:
        try:
            from view.webapp import run   # the HTML interface (needs pywebview)
            import webview  # noqa: F401
        except ImportError:
            from view.gui import run      # fallback: the simple tkinter window
            run(args.source)
            return 0
        mode = ("sictwopass" if args.sic else "twopass") if args.two_pass else (
            "sic" if args.sic else "sicxe")
        run(args.source, mode)
        return 0

    try:
        result, paths = assemble_to_files(args.source, args.output, args.sic, args.two_pass)
    except OSError as error:
        print(f"cannot read or write a file: {error}", file=sys.stderr)
        return 2

    mode_text = (" in two-pass SIC mode" if args.sic else " in two passes") if args.two_pass else (
        " in SIC mode" if args.sic else "")
    print(f"Assembled {args.source}{mode_text}: program {result.program_name or '(none)'}, "
          f"start {result.start_address:06X}, length {result.program_length:06X}, "
          f"entry {result.entry_address:06X}")
    if result.errors:
        print(f"{len(result.errors)} error(s):")
        for text in error_texts(result):
            print(f"  {text}")
    else:
        print("no errors")
    print("Wrote:")
    for path in (paths.object_file, paths.trace_file, paths.rearranged_file):
        print(f"  {path}")
    return 1 if result.errors else 0


if __name__ == "__main__":
    sys.exit(main())
