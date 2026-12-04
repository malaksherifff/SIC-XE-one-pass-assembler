import os
import tempfile
import unittest

from model.parser import parse_line
from model.rearranger import MoveReport
from model.records import MASK_WORD, ObjectWriter
from model.tables import LiteralTable, SymbolTable
from model.trace import Trace, littab_lines, rearrangement_report, statement_text, symtab_lines


class TestReport(unittest.TestCase):
    def test_moved_and_blocked_rows(self):
        lines = rearrangement_report([
            MoveReport("MSG", 2, True, "moved"),
            MoveReport("NEAR", 44, False, "line 45 (LDA NEAR) would go out of range of NEAR"),
        ])
        text = "\n".join(lines)
        self.assertIn("MSG", text)
        self.assertIn("moved", text)
        self.assertIn("not moved: line 45 (LDA NEAR) would go out of range of NEAR", text)

    def test_empty_report(self):
        self.assertIn("  no variables in the program", rearrangement_report([]))


class TestTables(unittest.TestCase):
    def test_symtab_shows_pending_references_oldest_first(self):
        symtab = SymbolTable()
        symtab.define("FIRST", 0x8)
        symtab.use("DONE", 0x12, "s1")
        symtab.use("DONE", 0x18, "s2")
        text = "\n".join(symtab_lines(symtab))
        self.assertRegex(text, r"FIRST\s+0008\s+yes\s+-")
        self.assertRegex(text, r"DONE\s+----\s+no\s+0012 0018")

    def test_empty_tables(self):
        self.assertIn("    (empty)", symtab_lines(SymbolTable()))
        self.assertIn("    (empty)", littab_lines(LiteralTable()))

    def test_littab_before_and_after_pool(self):
        littab = LiteralTable()
        littab.use("=X'01'", 0x15, "s")
        self.assertRegex("\n".join(littab_lines(littab)), r"=X'01'\s+1\s+----\s+no\s+0015")
        littab.place_pool(0x27)
        littab.get("=X'01'").references.clear()       # handed over to the corrections
        self.assertRegex("\n".join(littab_lines(littab)), r"=X'01'\s+1\s+0027\s+yes\s+-")


class TestTrace(unittest.TestCase):
    def test_statement_text(self):
        self.assertEqual(statement_text(parse_line(1, "PTR2    WORD    DONE")), "PTR2    WORD    DONE")
        self.assertEqual(statement_text(parse_line(1, "        FLOAT")), "        FLOAT")

    def test_block_has_every_part_and_open_record(self):
        symtab, littab = SymbolTable(), LiteralTable()
        writer = ObjectWriter("TESTFW", 0)
        symtab.define("MSG", 0)
        writer.add(0, bytes.fromhex("4F4B"))

        trace = Trace([MoveReport("MSG", 2, True, "moved")])
        trace.add_line(2, 0x0, parse_line(2, "MSG     BYTE    C'OK'"), bytes.fromhex("4F4B"),
                       [], symtab, littab, writer.snapshot())
        text = trace.text()

        self.assertLess(text.index("REARRANGEMENT REPORT"), text.index("ASSEMBLY TRACE"))
        self.assertIn("Line 2    LOCCTR 0000   MSG     BYTE    C'OK'", text)
        self.assertIn("Object code: 4F4B", text)
        self.assertIn("SYMTAB", text)
        self.assertIn("LITTAB", text)
        self.assertIn("HTESTFW000000000000", text)
        self.assertIn("T000000020004F4B   (open)", text)

    def test_no_code_and_messages(self):
        trace = Trace([])
        trace.add_line(3, 0x2, parse_line(3, "RESULT  RESW    1"), b"",
                       ["error: something"], SymbolTable(), LiteralTable(), [])
        self.assertIn("  Object code: -", trace.lines)
        self.assertIn("  error: something", trace.lines)

    def test_end_shows_finished_program(self):
        writer = ObjectWriter("TESTFW", 0)
        writer.add(5, bytes.fromhex("000002"), MASK_WORD)
        trace = Trace([])
        trace.add_line(17, 0x28, parse_line(17, "        END     FIRST"), b"", [],
                       SymbolTable(), LiteralTable(), writer.finish(0x28, 0x8))
        self.assertIn("    HTESTFW000000000028", trace.lines)
        self.assertIn("    E000008", trace.lines)

    def test_save(self):
        trace = Trace([])
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "t.txt")
            trace.save(path)
            with open(path, encoding="utf-8") as f:
                self.assertEqual(f.read(), trace.text())


if __name__ == "__main__":
    unittest.main()
