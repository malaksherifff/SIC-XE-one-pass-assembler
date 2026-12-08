import os
import tempfile
import unittest
from pathlib import Path

from model.assembler import LiteralRow, SymbolRow, assemble_file
from model.rearranger import MoveReport
from model.trace import (error_text, littab_lines, rearrangement_report, save_trace,
                         symtab_lines, trace_text)

TESTFW = str(Path(__file__).resolve().parent.parent / "input" / "TESTFW.txt")


class TestParts(unittest.TestCase):
    def test_report_moved_and_blocked_rows(self):
        text = "\n".join(rearrangement_report([
            MoveReport("MSG", 2, True, "moved"),
            MoveReport("NEAR", 44, False, "line 45 (LDA NEAR) would go out of range of NEAR"),
        ]))
        self.assertRegex(text, r"MSG\s+\(line\s+2\)\s+moved")
        self.assertIn("not moved: line 45 (LDA NEAR) would go out of range of NEAR", text)

    def test_empty_report_and_tables(self):
        self.assertIn("  no variables in the program", rearrangement_report([]))
        self.assertIn("    (empty)", symtab_lines([]))
        self.assertIn("    (empty)", littab_lines([]))

    def test_symtab_row(self):
        text = "\n".join(symtab_lines([SymbolRow("FIRST", 8, True, []),
                                      SymbolRow("DONE", None, False, [0x12, 0x18])]))
        self.assertRegex(text, r"FIRST\s+0008\s+yes\s+-")
        self.assertRegex(text, r"DONE\s+----\s+no\s+0012 0018")

    def test_littab_row(self):
        text = "\n".join(littab_lines([LiteralRow("=X'01'", 1, None, False, [0x15])]))
        self.assertRegex(text, r"=X'01'\s+1\s+----\s+no\s+0015")


class TestTESTFWTrace(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.result = assemble_file(TESTFW)
        cls.text = trace_text(cls.result)

    def test_report_comes_first(self):
        self.assertLess(self.text.index("REARRANGEMENT REPORT"), self.text.index("ASSEMBLY TRACE"))

    def test_one_block_per_rearranged_line(self):
        self.assertEqual(self.text.count("LOCCTR "), len(self.result.steps))
        self.assertIn("Line 1    (source line   1)  LOCCTR 0000   TESTFW  START   0", self.text)

    def test_forward_reference_is_pending_then_corrected(self):
        block = self._block("&STA    DONE")
        self.assertIn("Object code: 0C0000", block)
        self.assertRegex(block, r"DONE\s+----\s+no\s+0012")
        self.assertIn("(open)", block)
        done = self._block("DONE    RSUB")
        self.assertIn("DONE defined at 000024: 3 correction(s)", done)
        self.assertIn("T0000120300F0C0024", done)

    def test_end_block_shows_finished_program(self):
        end = self._block("END     FIRST")
        self.assertIn("HTESTFW000000000028", end)
        self.assertIn("E000008", end)
        self.assertNotIn("(open)", end)

    def test_errors_section(self):
        self.assertIn("ERRORS (0)", self.text)
        self.assertIn("  none", self.text)

    def test_save(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "trace.txt")
            save_trace(self.result, path)
            with open(path, encoding="utf-8") as f:
                self.assertEqual(f.read(), self.text)

    def _block(self, statement: str) -> str:
        """The trace block whose header line ends with `statement`."""
        for block in self.text.split("-" * 70):
            header = block.strip().splitlines()[0] if block.strip() else ""
            if header.endswith(statement):
                return block
        self.fail(f"no block for {statement}")


class TestErrorLineNumbers(unittest.TestCase):
    def test_moved_line_shows_both_numbers(self):
        root = Path(__file__).resolve().parent.parent
        result = assemble_file(str(root / "input" / "TEST3.txt"))
        texts = [error_text(result, e) for e in result.errors]
        self.assertTrue(texts[0].startswith("line 4 (source line 3): "), texts[0])

    def test_same_number_is_shown_once(self):
        result = assemble_file(str(Path(__file__).resolve().parent.parent / "input" / "TESTFW.txt"))
        self.assertEqual(error_text(result, "line 2: x"), "line 2: x")


if __name__ == "__main__":
    unittest.main()
