import unittest
from pathlib import Path

from model.assembler import Assembler, assemble_file
from model.parser import parse_source

CASES = Path(__file__).parent.parent / "input"


def run(text):
    return Assembler(parse_source(text)).run()


class TestTestfw(unittest.TestCase):
    def setUp(self):
        self.result = assemble_file(str(CASES / "TESTFW.txt"))

    def test_object_program_matches_the_reference(self):
        expected = (CASES / "TESTFW_expected_obj.txt").read_text(encoding="utf-8").split()
        self.assertEqual(self.result.object_lines, expected)
        self.assertEqual(self.result.errors, [])

    def test_header_values(self):
        self.assertEqual(self.result.program_name, "TESTFW")
        self.assertEqual(self.result.program_length, 0x28)
        self.assertEqual(self.result.entry_address, 0x08)

    def test_one_step_per_statement_and_the_last_shows_the_whole_file(self):
        self.assertEqual(len(self.result.steps), 17)
        self.assertEqual(self.result.steps[-1].records, self.result.object_lines)

    def test_pending_references_are_visible_in_the_steps(self):
        def pending(line_number):
            step = next(s for s in self.result.steps if s.line_number == line_number)
            return [row.pending for row in step.symbols if row.name == "DONE"]
        self.assertEqual(pending(8), [[0x12]])           # after &STA DONE
        self.assertEqual(pending(10), [[0x12, 0x18]])    # after JEQ DONE
        self.assertEqual(pending(15), [[]])              # DONE reached: list emptied


class TestSmallPrograms(unittest.TestCase):
    def test_undefined_symbol_is_reported_at_end(self):
        result = run("TEST    START   0\n"
                     "        LDA     NOPE\n"
                     "        END\n")
        self.assertEqual(result.errors, ["line 2: undefined symbol NOPE"])

    def test_duplicate_label_keeps_the_first_address(self):
        result = run("TEST    START   0\n"
                     "A       LDA     #1\n"
                     "A       LDA     #2\n"
                     "        END     A\n")
        self.assertEqual(result.errors, ["line 3: duplicate label A"])
        self.assertEqual(result.object_lines[0], "HTEST  000000000006")
        self.assertEqual(result.object_lines[-1], "E000000")

    def test_statement_with_an_error_writes_no_code_but_keeps_the_address(self):
        result = run("TEST    START   0\n"
                     "        ADDK    X,300\n"
                     "A       RSUB\n"
                     "        END     A\n")
        self.assertEqual(len(result.errors), 1)
        self.assertTrue(result.errors[0].startswith("line 2:"))
        self.assertEqual(result.object_lines[0], "HTEST  000000000006")
        self.assertEqual(result.object_lines[1:-1], ["T000003030004F0000"])
        self.assertEqual(result.object_lines[-1], "E000003")

    def test_correction_out_of_range_is_an_error_and_writes_nothing(self):
        result = run("TEST    START   0\n"
                     "        LDA     FAR\n"
                     "        RESB    5000\n"
                     "FAR     RSUB\n"
                     "        END\n")
        self.assertEqual(len(result.errors), 1)
        self.assertTrue(result.errors[0].startswith("line 2:"))
        self.assertIn("out of range", result.errors[0])

    def test_literal_pool_at_end_and_its_correction(self):
        result = run("TEST    START   0\n"
                     "        LDA     =C'EOF'\n"
                     "        END\n")
        self.assertEqual(result.errors, [])
        self.assertEqual(result.object_lines, [
            "HTEST  000000000006",
            "T00000006000032000454F46",     # LDA with dummy zeros + the pool bytes
            "T00000003000032000",           # correction for LDA
            "E000000",
        ])
        self.assertEqual(result.steps[-1].code, "454F46")   # END line shows its pool (R7)

    def test_ltorg_line_shows_the_pool_bytes(self):
        result = run("TEST    START   0\n"
                     "        LDA     =X'01'\n"
                     "        LTORG\n"
                     "        END\n")
        ltorg = result.steps[2]
        self.assertEqual(ltorg.code, "01")                  # R7: the object code produced
        self.assertEqual(result.steps[-1].code, "")         # nothing left for END



class TestMemoryLimit(unittest.TestCase):
    def test_program_past_ffff_is_an_error(self):
        result = run("P START FFFFF\n RSUB\n RSUB\n END")
        self.assertEqual(result.errors, ["line 4: the program ends at 100004, past the end of memory (FFFFF)"])

    def test_program_ending_at_fffff_is_fine(self):
        self.assertEqual(run("P START FFFFD\n RSUB\n END").errors, [])


if __name__ == "__main__":
    unittest.main()
