"""Two-pass SIC/XE and SIC modes: no dummy zeros or correction records."""
import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from controller.snapshot import snapshot_file
from main import main
from model.assembler import Assembler, assemble_file
from model.parser import parse_source
from model.rearranger import rearrange
from model.two_pass import TwoPassAssembler, assemble_file_two_pass
from view.webapp import Api

INPUT = Path(__file__).resolve().parent.parent / "input"
TESTFW = str(INPUT / "TESTFW.txt")


def memory(object_lines):
    """Bytes in memory after loading every T record in order (corrections overwrite)."""
    loaded = {}
    for line in object_lines:
        if line.startswith("T"):
            start, code = int(line[1:7], 16), bytes.fromhex(line[12:])
            for offset, byte in enumerate(code):
                loaded[start + offset] = byte
    return loaded


def run(text):
    return TwoPassAssembler(parse_source(text)).run()


def run_sic(text):
    statements = rearrange(parse_source(text), sic=True).statements
    return TwoPassAssembler(statements, sic=True).run()


class TestTestfw(unittest.TestCase):
    def setUp(self):
        self.one = assemble_file(TESTFW)
        self.two = assemble_file_two_pass(TESTFW)

    def test_same_program_after_loading(self):
        self.assertEqual(self.two.errors, [])
        self.assertEqual(memory(self.two.object_lines), memory(self.one.object_lines))
        self.assertEqual((self.two.program_length, self.two.entry_address),
                         (self.one.program_length, self.one.entry_address))

    def test_object_program(self):
        self.assertEqual(self.two.object_lines, [
            "HTESTFW000000000028",
            "T000000020004F4B",
            "T0000050303F000002",
            "T0000080701F0100050F100002",
            "T00000F0300F000002",
            "T0000120300F0C0024",
            "T0000150903F1B200F332009000024",
            "T00001E0A000C0B410F810054F000001",
            "E000008",
        ])

    def test_no_dummy_zeros_and_no_pending_references(self):
        for step in self.two.steps:
            for row in step.symbols + step.literals:
                self.assertEqual(row.pending, [], f"line {step.line_number}: {row}")
        jeq = next(s for s in self.two.steps if "JEQ" in s.source)
        self.assertNotEqual(jeq.code, "332000")        # one-pass writes this, then corrects it

    def test_symtab_is_full_from_the_first_line(self):
        first = self.two.steps[0]
        self.assertTrue(all(row.defined for row in first.symbols))
        self.assertIn("pass 1", first.notes[0])

    def test_all_error_free_inputs_load_the_same(self):
        for path in sorted(INPUT.glob("TEST*.txt")):
            if "expected" in path.stem:
                continue
            one, two = assemble_file(str(path)), assemble_file_two_pass(str(path))
            with self.subTest(file=path.name):
                self.assertEqual(len(two.errors), len(one.errors))
                if not one.errors:
                    self.assertEqual(memory(two.object_lines), memory(one.object_lines))


class TestPasses(unittest.TestCase):
    def test_literal_pool_addresses_come_from_pass_1(self):
        result = run("P START 0\n LDA =C'AB'\n LTORG\n STA =C'AB'\n LDB =X'05'\n END")
        self.assertEqual(result.errors, [])
        # LDA, pool AB at 3, STA, LDB, pool 05 at B: one record, no corrections
        self.assertEqual(result.object_lines[1], "T0000000C00003200041420F2FFB6B200005")
        self.assertEqual(len(result.object_lines), 3)

    def test_undefined_symbol_is_reported_on_its_line_with_no_code(self):
        result = run("P START 0\n LDA NOPE\n RSUB\n END")
        self.assertEqual(result.errors, ["line 2: undefined symbol NOPE"])
        self.assertEqual(result.steps[1].code, "")

    def test_missing_end_still_places_the_last_pool(self):
        source = "P START 0\n LDA =C'AB'\n RSUB\n"
        one, two = Assembler(parse_source(source)).run(), run(source)
        self.assertEqual(two.errors, ["line 3: missing END"])        # not "undefined symbol =C'AB'"
        self.assertEqual(memory(two.object_lines), memory(one.object_lines))

    def test_duplicate_label(self):
        result = run("P START 0\nA RSUB\nA RSUB\n END")
        self.assertEqual(result.errors, ["line 3: duplicate label A"])

    def test_sic_two_pass_resolves_forward_instruction_references(self):
        source = "P START 1000\n LDA TARGET\n RSUB\nTARGET LDA 4096\n END TARGET"
        statements = rearrange(parse_source(source), sic=True).statements
        one = Assembler(statements, sic=True).run()
        two = TwoPassAssembler(statements, sic=True).run()

        self.assertEqual(two.errors, [])
        self.assertTrue(two.sic)
        self.assertTrue(two.two_pass)
        self.assertEqual(two.steps[1].code, "001006")
        self.assertEqual((two.program_length, two.entry_address), (9, 0x1006))
        self.assertEqual(memory(two.object_lines), memory(one.object_lines))
        self.assertFalse(any("correction" in note.lower()
                             for step in two.steps for note in step.notes))
        self.assertTrue(all(not row.pending for step in two.steps
                            for row in step.symbols + step.literals))

    def test_sic_two_pass_uses_pass_one_literal_pool_addresses(self):
        result = run_sic("P START 0\n LDA =C'AB'\n LTORG\n STA =C'AB'\n END")

        self.assertEqual(result.errors, [])
        self.assertEqual(result.steps[1].code, "000003")
        self.assertEqual(result.steps[2].code, "4142")
        self.assertEqual(result.steps[3].code, "0C0003")

    def test_sic_two_pass_reports_undefined_names_on_the_using_line(self):
        result = run_sic("P START 0\n LDA MISSING\n RSUB\n END")

        self.assertEqual(result.errors, ["line 2: undefined symbol MISSING"])
        self.assertEqual(result.steps[1].code, "")


class TestEntryPoints(unittest.TestCase):
    def test_main_two_pass_flag(self):
        with tempfile.TemporaryDirectory() as folder:
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                code = main([TESTFW, "--two-pass", "-o", folder])
            trace = Path(folder, "TESTFW_student_trace.txt").read_text(encoding="utf-8")
        self.assertEqual(code, 0)
        self.assertIn("in two passes", out.getvalue())
        self.assertTrue(trace.startswith("MODE: TWO-PASS"))

    def test_sic_two_pass_cli_and_gui_modes(self):
        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder, "SIC.txt")
            source.write_text("P START 0\n LDA TARGET\nTARGET RSUB\n END TARGET\n",
                              encoding="utf-8")
            output = io.StringIO()
            with contextlib.redirect_stdout(output):
                code = main([str(source), "--sic", "--two-pass", "-o", folder])
            trace = Path(folder, "SIC_student_trace.txt").read_text(encoding="utf-8")
            api = Api(str(source))
            snapshot = api.set_mode("sictwopass")

        self.assertEqual(code, 0)
        self.assertIn("two-pass SIC mode", output.getvalue())
        self.assertIn("MODE: TWO-PASS SIC", trace)
        self.assertEqual(snapshot["mode"], "sictwopass")
        self.assertEqual(snapshot["errors"], [])

    def test_snapshot_and_gui_mode(self):
        self.assertEqual(snapshot_file(TESTFW, two_pass=True)["mode"], "twopass")
        api = Api(TESTFW)
        self.assertEqual(api.set_mode("twopass")["mode"], "twopass")
        self.assertEqual(api.mode(), "twopass")
        self.assertEqual(api.set_mode("sicxe")["mode"], "sicxe")


if __name__ == "__main__":
    unittest.main()
