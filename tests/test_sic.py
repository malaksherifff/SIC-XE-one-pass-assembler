"""SIC mode (extra feature): 3-byte instructions, 15-bit addresses, one relocation bit per word."""
import tempfile
import unittest
from pathlib import Path

from controller.snapshot import _relocated_digits, snapshot_file
from model.assembler import Assembler, assemble_file
from model.parser import parse_source
from model.rearranger import rearrange
from model.sic import sic_encode, sic_statement_size

PROG1 = """\
Prog1   START   0000
ZERO    WORD    0
THREE   WORD    3
INDEX   RESW    1
        LDA     ZERO
        STA     INDEX
        LDA     MSG
        STA     TEMP
        JSUB    SUBRTN
LOOP    LDX     INDEX
        LDA     ZERO
        STA     ALPHA,X
        LDA     INDEX
        ADD     THREE
        STA     INDEX
        COMP    K300
        TIX     TWENTY
        JLT     LOOP
        J       EXIT
MSG     BYTE    C'A'
TEMP    RESW    1
ALPHA   RESW    100
K300    WORD    100
TWENTY  WORD    20
SUBRTN  LDA     K300
EXIT    RSUB
        END     0000
"""


def run(text):
    return Assembler(parse_source(text), sic=True).run()


def write_source(folder, text, name="PROG.txt"):
    path = Path(folder) / name
    path.write_text(text, encoding="utf-8")
    return str(path)


class TestEncoding(unittest.TestCase):
    def test_direct_and_indexed_addresses(self):
        result = run("X START 0\n LDA ZERO\n STA ALPHA,X\n RSUB\nZERO WORD 0\nALPHA RESW 1\n END")
        self.assertEqual(result.errors, [])
        program = "".join(result.object_lines)
        self.assertIn("4C0000", program)                   # RSUB
        self.assertIn("T000003038000C800C", result.object_lines)  # STA ALPHA,X: x bit + 00C

    def test_every_instruction_is_three_bytes(self):
        statement = parse_source(" LDA ZERO\n")[0]
        self.assertEqual(sic_statement_size(statement), (3, None))

    def test_sicxe_only_syntax_is_rejected(self):
        cases = {"LDA #5": "# and @ do not exist in SIC",
                 "+LDA A": "prefix + does not exist in SIC",
                 "CLEAR A": "CLEAR is a SIC/XE instruction"}
        for line, message in cases.items():
            with self.subTest(line=line):
                errors = run(f"X START 0\n {line}\nA WORD 1\n END").errors
                self.assertEqual(len(errors), 1)
                self.assertIn(message, errors[0])

    def test_address_above_15_bits_is_an_error(self):
        errors = run("X START 0\n LDA A\nB RESB 32768\nA WORD 1\n END").errors
        self.assertEqual(len(errors), 2)
        self.assertIn("SIC address 8003 is above 7FFF", errors[0])
        self.assertIn("past the end of memory (7FFF)", errors[1])    # A itself is past 32 KB

    def test_program_past_7fff_is_an_error(self):
        errors = run("X START 7FFE\n RSUB\n END")
        self.assertEqual(errors.errors, ["line 3: the program ends at 8000, past the end of memory (7FFF)"])

    def test_sic_errors_are_explained(self):
        from controller.troubleshoot import explain
        for message, title in [("# and @ do not exist in SIC (only in SIC/XE)", "SIC/XE syntax"),
                               ("prefix + does not exist in SIC (only in SIC/XE)", "SIC/XE syntax"),
                               ("CLEAR is a SIC/XE instruction, not available in SIC", "SIC/XE-only instruction"),
                               ("SIC address 8003 is above 7FFF (15 bits)", "Address above 15 bits")]:
            self.assertEqual(explain(message)["title"], title)

    def test_number_operand_is_absolute(self):
        statement = parse_source(" LDA 256\n")[0]
        result = sic_encode(statement, 0, {}, {})
        self.assertEqual(result.code.hex().upper(), "000100")
        self.assertFalse(result.relocatable)


class TestRecords(unittest.TestCase):
    def setUp(self):
        with tempfile.TemporaryDirectory() as folder:
            self.result = assemble_file(write_source(folder, PROG1), sic=True)

    def test_prog1_assembles_without_errors(self):
        self.assertEqual(self.result.errors, [])
        self.assertTrue(self.result.sic)

    def test_one_relocation_bit_per_word(self):
        lines = self.result.object_lines
        self.assertIn("T0001391E3DC0000640000140000000C00060000090C000A4800000400060000000C800D", lines)
        self.assertIn("T00015715FC00000061800030C00062801392C013C38014E3C0000", lines)

    def test_corrections_mark_their_single_word(self):
        corrections = [line for line in self.result.object_lines if line.startswith("T") and line[7:9] == "03"]
        self.assertTrue(corrections)
        self.assertTrue(all(line[9:12] in ("800", "000") for line in corrections))

    def test_records_hold_whole_words(self):
        for line in self.result.object_lines:
            if line.startswith("T") and line[9:12] != "000":
                self.assertEqual(int(line[7:9], 16) % 3, 0, line)

    def test_end_takes_a_hex_address(self):
        result = run("X START 0\n LDA ZERO\n RSUB\nZERO WORD 0\n END 0003")
        self.assertEqual(result.entry_address, 3)
        self.assertEqual(result.object_lines[-1], "E000003")


class TestRearranger(unittest.TestCase):
    def test_all_variables_move_in_sic(self):
        # B and C are in reach of format 3, so SIC/XE leaves them; SIC has no such check
        statements = parse_source("X START 0\n LDA A\n RSUB\nA WORD 1\n"
                                  "B RESB 5000\nC WORD 2\n LDA C\n END")
        order = lambda result: [s.label or s.mnemonic for s in result.statements]
        self.assertEqual(order(rearrange(statements)), ["X", "A", "LDA", "RSUB", "B", "C", "LDA", "END"])
        self.assertEqual(order(rearrange(statements, sic=True)), ["X", "A", "B", "C", "LDA", "RSUB", "LDA", "END"])


class TestSnapshot(unittest.TestCase):
    def test_relocated_digits_follow_the_word_bits(self):
        self.assertEqual(_relocated_digits(0x800, 60, sic=True), [2, 3, 4, 5])
        self.assertEqual(_relocated_digits(0xA00, 60, sic=True), [2, 3, 4, 5, 14, 15, 16, 17])

    def test_snapshot_has_mode_and_sic_anatomy(self):
        with tempfile.TemporaryDirectory() as folder:
            path = write_source(folder, PROG1)
            sic = snapshot_file(path, sic=True)
            sicxe = snapshot_file(path)
        self.assertEqual(sic["mode"], "sic")
        self.assertEqual(sicxe["mode"], "sicxe")
        kinds = {step["anatomy"]["kind"] for step in sic["steps"] if step.get("anatomy")}
        self.assertIn("sic", kinds)
        self.assertFalse(any(kind.startswith("format") for kind in kinds), kinds)


class TestEntryPoints(unittest.TestCase):
    def test_main_sic_flag(self):
        import contextlib
        import io
        from main import main
        with tempfile.TemporaryDirectory() as folder:
            source = write_source(folder, PROG1)
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = main([source, "--sic", "-o", folder])
            self.assertEqual(code, 0)
            self.assertIn("in SIC mode", out.getvalue())
            obj = Path(folder, "PROG_student_obj.txt").read_text(encoding="utf-8").split()
        self.assertIn("T00015715FC00000061800030C00062801392C013C38014E3C0000", obj)

    def test_gui_mode_switch(self):
        from view.webapp import Api
        with tempfile.TemporaryDirectory() as folder:
            api = Api(write_source(folder, PROG1))
            self.assertEqual(api.mode(), "sicxe")
            self.assertEqual(api.set_mode(True)["mode"], "sic")
            self.assertEqual(api.mode(), "sic")
            self.assertEqual(api.set_mode(False)["mode"], "sicxe")
        self.assertIsNone(Api().set_mode(True))        # no file open yet


if __name__ == "__main__":
    unittest.main()
