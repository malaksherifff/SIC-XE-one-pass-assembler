import unittest

from model.parser import parse_source
from model.rearranger import is_variable, rearrange, rearranged_text


def run(text):
    return rearrange(parse_source(text))


def order(result):
    return [s.label or s.mnemonic for s in result.statements]


def status(result):
    return {r.label: r.moved for r in result.report}


class TestIsVariable(unittest.TestCase):
    def check(self, line):
        return is_variable(parse_source(line + "\n")[0])

    def test_yes(self):
        for line in ("A RESW 1", "A RESB 4", "A BYTE C'X'", "A WORD 5", "A WORD -3"):
            self.assertTrue(self.check(line), line)

    def test_no(self):
        for line in (" RESW 1", "A WORD BUFFER", "A LDA X", "A WORD 3,4"):
            self.assertFalse(self.check(line), line)


class TestMoving(unittest.TestCase):
    def test_simple_move_keeps_relative_order(self):
        r = run("P START 0\n LDA A\n STA B\nA WORD 5\nB RESW 1\n END\n")
        self.assertEqual(order(r), ["P", "A", "B", "LDA", "STA", "END"])
        self.assertEqual(status(r), {"A": True, "B": True})

    def test_start_first_end_last_instructions_keep_order(self):
        r = run("P START 0\n LDA A\nX RSUB\n LTORG\nA WORD 1\n J X\n END A\n")
        self.assertEqual(order(r), ["P", "A", "LDA", "X", "LTORG", "J", "END"])
        self.assertEqual(r.statements[-1].operand, "A")

    def test_word_with_label_and_unlabeled_data_stay(self):
        r = run("P START 0\n LDA A\nPTR WORD A\n WORD 7\n RESB 2\nA RESW 1\n END\n")
        self.assertEqual(order(r), ["P", "A", "LDA", "PTR", "WORD", "RESB", "END"])
        self.assertFalse(status(r)["PTR"])

    def test_no_start_moves_to_the_top(self):
        r = run(" LDA A\nA WORD 1\n END\n")
        self.assertEqual(order(r), ["A", "LDA", "END"])

    def test_nothing_to_move(self):
        r = run("P START 0\n RSUB\n END\n")
        self.assertEqual(order(r), ["P", "RSUB", "END"])
        self.assertEqual(r.report, [])

    def test_empty_input(self):
        self.assertEqual(rearrange([]).statements, [])


class TestBlocking(unittest.TestCase):
    # V is 6 bytes behind LDA V now, but moving it to the top is 2106 bytes away.
    FAR = "P START 0\n RESB 2100\nV WORD 5\n LDA V\n END\n"

    def test_far_move_is_blocked_and_names_the_instruction(self):
        r = run(self.FAR)
        self.assertEqual(order(r), ["P", "RESB", "V", "LDA", "END"])
        self.assertFalse(status(r)["V"])
        self.assertIn("LDA V", r.report[0].reason)
        self.assertIn("line 4", r.report[0].reason)

    def test_format_4_and_6_do_not_block(self):
        r = run("P START 0\n RESB 2100\nV WORD 5\n +LDA V\n END\n")
        self.assertTrue(status(r)["V"])
        r = run("P START 0\n RESB 2100\nV WORD 5\n &LDA V\n END\n")
        self.assertTrue(status(r)["V"])

    def test_instruction_already_out_of_range_does_not_block(self):
        r = run("P START 0\n LDA V\n RESB 2100\nV WORD 5\n END\n")
        self.assertTrue(status(r)["V"])

    def test_indexed_immediate_indirect_are_checked_too(self):
        for operand in ("V,X", "#V", "@V"):
            r = run(f"P START 0\n RESB 2100\nV WORD 5\n LDA {operand}\n END\n")
            self.assertFalse(status(r)["V"], operand)

    def test_earlier_accepted_move_is_rechecked(self):
        # W moves fine alone. Moving V as well pushes LDA W out of range.
        text = "P START 0\n RESB 2040\nW WORD 1\n LDA W\nV RESB 10\n END\n"
        r = run(text)
        self.assertTrue(status(r)["W"])
        self.assertFalse(status(r)["V"])
        self.assertIn("LDA W", r.report[1].reason)
        self.assertEqual(order(r), ["P", "W", "RESB", "LDA", "V", "END"])

    def test_literal_reference_is_checked(self):
        # the pool is at END, far from the top, so moving does not help it:
        # a near literal stays near.
        r = run("P START 0\n LDA =C'A'\nV WORD 1\n END\n")
        self.assertTrue(status(r)["V"])


class TestOutputText(unittest.TestCase):
    def test_text_uses_the_original_lines(self):
        r = run("P START 0\n LDA A\nA WORD 5\n END\n")
        self.assertEqual(rearranged_text(r.statements),
                         "P START 0\nA WORD 5\n LDA A\n END\n")


class TestCustomFile(unittest.TestCase):
    def test_test_custom(self):
        from pathlib import Path
        from model.parser import parse_file
        path = Path(__file__).resolve().parent.parent / "input" / "TEST_CUSTOM.txt"
        statements = parse_file(path)
        r = rearrange(statements)
        self.assertEqual(len(r.statements), len(statements))
        self.assertEqual(r.statements[0].mnemonic, "START")
        self.assertEqual(r.statements[-1].mnemonic, "END")


if __name__ == "__main__":
    unittest.main()
