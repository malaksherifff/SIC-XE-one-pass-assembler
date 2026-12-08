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


def pass2(result):
    """The steps of pass 2 (pass 1 steps come first and write no code)."""
    return [s for s in result.steps if s.pass_number == 2]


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

    def test_symtab_is_full_from_the_first_line_of_pass_2(self):
        first = pass2(self.two)[0]
        self.assertTrue(all(row.defined for row in first.symbols))
        self.assertIn("pass 1 done", self.two.steps[len(pass2(self.two)) - 1].notes[-1])

    def test_pass_1_steps_come_first_and_fill_symtab_one_label_at_a_time(self):
        steps = self.two.steps
        first_pass = [s for s in steps if s.pass_number == 1]
        self.assertEqual(len(first_pass), len(pass2(self.two)))      # every line twice
        self.assertEqual(steps[:len(first_pass)], first_pass)        # pass 1 first
        self.assertEqual(first_pass[0].symbols, [])                  # nothing known at START
        counts = [sum(row.defined for row in s.symbols) for s in first_pass]
        self.assertEqual(counts, sorted(counts))                     # SYMTAB only grows
        self.assertEqual(counts[-1], len(pass2(self.two)[0].symbols))
        self.assertTrue(all(s.code == "" and s.records == [] for s in first_pass))
        # LOCCTR walks the same addresses in both passes
        self.assertEqual([s.address for s in first_pass], [s.address for s in pass2(self.two)])

    def test_one_pass_steps_have_no_pass_number(self):
        self.assertTrue(all(s.pass_number == 0 for s in self.one.steps))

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

    def test_pass_2_uses_saved_pass_1_addresses(self):
        class WrongPass2Sizer(TwoPassAssembler):
            def _pass1(self):
                super()._pass1()
                self.size_of = lambda statement: (99, None)

        result = WrongPass2Sizer(parse_source(
            "P START 100\n LDA TARGET\n RSUB\nTARGET LDA 4096\n END"
        )).run()
        first_pass = [step for step in result.steps if step.pass_number == 1]
        second_pass = pass2(result)

        self.assertEqual([step.address for step in second_pass],
                         [step.address for step in first_pass])
        self.assertEqual([step.address for step in second_pass],
                         [0x100, 0x100, 0x103, 0x106, 0x109])
        self.assertEqual(result.program_length, 9)

    def test_undefined_symbol_is_reported_on_its_line_with_no_code(self):
        result = run("P START 0\n LDA NOPE\n RSUB\n END")
        self.assertEqual(result.errors, ["line 2: undefined symbol NOPE"])
        self.assertEqual(pass2(result)[1].code, "")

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
        self.assertEqual(pass2(two)[1].code, "001006")
        self.assertEqual((two.program_length, two.entry_address), (9, 0x1006))
        self.assertEqual(memory(two.object_lines), memory(one.object_lines))
        self.assertFalse(any("correction" in note.lower()
                             for step in two.steps for note in step.notes))
        self.assertTrue(all(not row.pending for step in two.steps
                            for row in step.symbols + step.literals))

    def test_sic_two_pass_uses_pass_one_literal_pool_addresses(self):
        result = run_sic("P START 0\n LDA =C'AB'\n LTORG\n STA =C'AB'\n END")

        self.assertEqual(result.errors, [])
        self.assertEqual(pass2(result)[1].code, "000003")
        self.assertEqual(pass2(result)[2].code, "4142")
        self.assertEqual(pass2(result)[3].code, "0C0003")

    def test_sic_two_pass_reports_undefined_names_on_the_using_line(self):
        result = run_sic("P START 0\n LDA MISSING\n RSUB\n END")

        self.assertEqual(result.errors, ["line 2: undefined symbol MISSING"])
        self.assertEqual(pass2(result)[1].code, "")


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


class TestPassesInTheGui(unittest.TestCase):
    def test_snapshot_marks_each_step_with_its_pass(self):
        data = snapshot_file(TESTFW, two_pass=True)
        start = data["pass2Start"]
        self.assertEqual(start * 2, len(data["steps"]))
        self.assertEqual({s["pass"] for s in data["steps"][:start]}, {1})
        self.assertEqual({s["pass"] for s in data["steps"][start:]}, {2})
        # lines are numbered again in pass 2
        self.assertEqual([s["line"] for s in data["steps"][:start]],
                         [s["line"] for s in data["steps"][start:]])
        self.assertEqual(data["steps"][start]["line"], 1)
        first_pass = data["steps"][:start]
        self.assertTrue(all(s["anatomy"]["kind"] == "pass1" and s["records"] == [] for s in first_pass))
        self.assertIn("goes into SYMTAB", first_pass[1]["anatomy"]["explanation"])

    def test_errors_point_to_pass_2(self):
        source = "P START 0\nA LDA B\nA RESW 1\nB RESW 1\n END A\n"
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "dup.txt"
            path.write_text(source, encoding="utf-8")
            data = snapshot_file(str(path), two_pass=True)
        self.assertTrue(data["errors"])
        for error in data["errors"]:
            self.assertEqual(data["steps"][error["step"]]["pass"], 2)

    def test_one_pass_snapshot_has_no_passes(self):
        data = snapshot_file(TESTFW)
        self.assertEqual(data["pass2Start"], 0)
        self.assertTrue(all(s["pass"] is None for s in data["steps"]))
        self.assertEqual([s["line"] for s in data["steps"]], list(range(1, len(data["steps"]) + 1)))

    def test_trace_shows_both_passes(self):
        from model.trace import trace_text
        text = trace_text(assemble_file_two_pass(TESTFW))
        self.assertLess(text.index("PASS 1:"), text.index("PASS 2:"))
        self.assertNotIn("PASS 1:", trace_text(assemble_file(TESTFW)))

