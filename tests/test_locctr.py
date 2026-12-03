import unittest

from model.locctr import compute_locctr
from model.parser import parse_source


def run(text: str):
    return compute_locctr(parse_source(text))


class TestAddresses(unittest.TestCase):
    SIMPLE = (
        "COPY   START  1000\n"
        "FIRST  LDA    ALPHA\n"
        "       ADD    BETA\n"
        "ALPHA  WORD   5\n"
        "BETA   RESW   1\n"
        "       END    FIRST\n"
    )

    def test_addresses_of_each_line(self):
        r = run(self.SIMPLE)
        self.assertEqual([l.address for l in r.lines],
                         [0x1000, 0x1000, 0x1003, 0x1006, 0x1009, 0x100C])

    def test_symbol_table(self):
        r = run(self.SIMPLE)
        self.assertEqual(r.symbols, {"FIRST": 0x1000, "ALPHA": 0x1006, "BETA": 0x1009})

    def test_name_start_and_length(self):
        r = run(self.SIMPLE)
        self.assertEqual(r.program_name, "COPY")
        self.assertEqual(r.start_address, 0x1000)
        self.assertEqual(r.program_length, 0x0C)
        self.assertEqual(r.errors, [])

    def test_start_is_hex(self):
        r = run("P START 1F\n  END\n")
        self.assertEqual(r.start_address, 0x1F)

    def test_missing_start_operand_means_zero(self):
        r = run("P START\nA RSUB\n END\n")
        self.assertEqual(r.symbols["A"], 0)
        self.assertEqual(r.errors, [])

    def test_bad_start_address(self):
        r = run("P START XYZ\n END\n")
        self.assertEqual(r.start_address, 0)
        self.assertEqual(len(r.errors), 1)

    def test_formats_have_right_sizes(self):
        r = run("P START 0\n"
                "A FIX\n"          # 1
                "B CLEAR A\n"      # 2
                "C +LDA X\n"       # 4
                "D ADDK A,5\n"     # 3
                "E &LDA X\n"       # 3
                "F RSUB\n"         # 3
                "G RESB 10\n"
                " END\n")
        self.assertEqual([r.symbols[n] for n in "ABCDEFG"],
                         [0, 1, 3, 7, 10, 13, 16])
        self.assertEqual(r.program_length, 26)

    def test_byte_and_resw(self):
        r = run("P START 100\nA BYTE C'EOF'\nB BYTE X'F1'\nC RESW 4\n END\n")
        self.assertEqual(r.symbols, {"A": 0x100, "B": 0x103, "C": 0x104})
        self.assertEqual(r.program_length, 3 + 1 + 12)


class TestErrors(unittest.TestCase):
    def test_duplicate_label_keeps_first_and_still_advances(self):
        r = run("P START 0\nA RSUB\nA RSUB\nB RSUB\n END\n")
        self.assertEqual(r.symbols["A"], 0)
        self.assertEqual(r.symbols["B"], 6)
        self.assertEqual(len(r.errors), 1)
        self.assertIn("duplicate", r.errors[0])

    def test_unknown_instruction_takes_no_space(self):
        r = run("P START 0\nA FOO X\nB RSUB\n END\n")
        self.assertEqual(r.symbols["B"], 0)
        self.assertEqual(len(r.errors), 1)

    def test_bad_prefix_still_advances_by_size(self):
        r = run("P START 0\nA +CLEAR A\nB RSUB\n END\n")
        self.assertEqual(r.symbols["B"], 2)
        self.assertEqual(len(r.errors), 1)

    def test_missing_end(self):
        r = run("P START 0\nA RSUB\n")
        self.assertTrue(any("END" in e for e in r.errors))
        self.assertEqual(r.program_length, 3)

    def test_second_start_is_an_error(self):
        r = run("P START 0\nA RSUB\n START 50\nB RSUB\n END\n")
        self.assertEqual(r.symbols["B"], 3)
        self.assertEqual(len(r.errors), 1)

    def test_statements_after_end_are_ignored(self):
        r = run("P START 0\n END\nA RSUB\n")
        self.assertNotIn("A", r.symbols)

    def test_empty_input_does_not_crash(self):
        r = run("")
        self.assertEqual(r.program_length, 0)

    def test_no_start_begins_at_zero(self):
        r = run("A RSUB\n END\n")
        self.assertEqual(r.symbols["A"], 0)


class TestLiterals(unittest.TestCase):
    def test_pool_at_end(self):
        r = run("P START 0\n LDA =C'EOF'\n LDA =X'05'\n END\n")
        self.assertEqual([(l.text, l.address, l.size) for l in r.literals],
                         [("=C'EOF'", 6, 3), ("=X'05'", 9, 1)])
        self.assertEqual(r.program_length, 10)

    def test_same_literal_used_twice_is_stored_once(self):
        r = run("P START 0\n LDA =C'EOF'\n STA =C'EOF'\n END\n")
        self.assertEqual(len(r.literals), 1)
        self.assertEqual(r.program_length, 9)

    def test_pool_at_ltorg(self):
        r = run("P START 0\n LDA =C'AB'\n LTORG\nX RSUB\n END\n")
        self.assertEqual(r.literals[0].address, 3)
        self.assertEqual(r.symbols["X"], 5)

    def test_literal_in_earlier_pool_is_reused(self):
        r = run("P START 0\n LDA =C'AB'\n LTORG\n LDA =C'AB'\n END\n")
        self.assertEqual(len(r.literals), 1)

    def test_new_literal_after_ltorg_goes_in_next_pool(self):
        r = run("P START 0\n LDA =C'A'\n LTORG\n LDA =C'B'\n END\n")
        self.assertEqual([l.text for l in r.literals], ["=C'A'", "=C'B'"])
        self.assertEqual(r.literals[1].address, 3 + 1 + 3)

    def test_bad_literal_reports_error(self):
        r = run("P START 0\n LDA =X'ABC'\n END\n")
        self.assertEqual(len(r.errors), 1)


class TestCustomFile(unittest.TestCase):
    def test_runs_on_test_custom(self):
        from pathlib import Path
        from model.parser import parse_file
        path = Path(__file__).resolve().parent.parent / "input" / "TEST_CUSTOM.txt"
        r = compute_locctr(parse_file(path))
        self.assertEqual(r.errors, [])
        self.assertGreater(r.program_length, 0)


if __name__ == "__main__":
    unittest.main()
