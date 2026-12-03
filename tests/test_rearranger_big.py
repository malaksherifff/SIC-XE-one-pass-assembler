"""Big rearranger test: runs on input/TEST_REARRANGE.txt.

That file has 17 labeled data lines (14 should move, 3 must stay) and one
example of every error the address pass can find.
"""

import unittest
from pathlib import Path

from model.locctr import compute_locctr
from model.parser import parse_file
from model.rearranger import (_addresses, _displacement, _in_range,
                              _target_name, rearrange)

PATH = Path(__file__).resolve().parent.parent / "input" / "TEST_REARRANGE.txt"

MOVED = ["BADHEX", "BADRSW", "BADRSB", "NOOPER", "V1", "RETADR", "COUNT", "STEP",
         "TOTAL", "MSG", "LIMIT", "MASK", "BIGBUF", "LASTVAR"]
STAYED = ["NEAR", "W1", "PTR"]


class TestBigRearrangement(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.original = parse_file(PATH)
        cls.result = rearrange(cls.original)
        cls.new = cls.result.statements
        cls.report = {r.label: r for r in cls.result.report}

    def test_no_line_is_lost_or_added(self):
        self.assertEqual(len(self.new), len(self.original))
        self.assertEqual({id(s) for s in self.new}, {id(s) for s in self.original})

    def test_start_first_and_end_last(self):
        self.assertEqual(self.new[0].mnemonic, "START")
        self.assertEqual(self.new[-1].mnemonic, "END")
        self.assertEqual(self.new[-1].operand, "FIRST")

    def test_which_variables_moved_and_which_stayed(self):
        self.assertEqual([l for l, r in self.report.items() if r.moved], MOVED)
        self.assertEqual([l for l, r in self.report.items() if not r.moved], STAYED)

    def test_moved_variables_sit_right_after_start_in_original_order(self):
        labels = [s.label for s in self.new[1:1 + len(MOVED)]]
        self.assertEqual(labels, MOVED)

    def test_blocked_reasons_name_the_instruction(self):
        self.assertIn("LDA NEAR", self.report["NEAR"].reason)
        self.assertIn("LDA W1", self.report["W1"].reason)
        self.assertIn("never moved", self.report["PTR"].reason)

    def test_stayed_variables_keep_their_relative_order(self):
        rest = [s.label for s in self.new if s.label in STAYED]
        self.assertEqual(rest, STAYED)

    def test_code_keeps_its_original_order(self):
        def code(statements):
            return [s.line_number for s in statements
                    if s.label not in MOVED]
        self.assertEqual(code(self.new), code(self.original))

    def test_unlabeled_data_stays(self):
        words = [s for s in self.new[1 + len(MOVED):] if s.mnemonic in ("WORD", "RESB")
                 and not s.label]
        self.assertGreaterEqual(len(words), 4)       # WORD 7, RESB 2, and the big RESBs

    def test_program_length_does_not_change(self):
        before = compute_locctr(self.original).program_length
        after = compute_locctr(self.new).program_length
        self.assertEqual(before, after)

    def test_format_3_in_range_before_is_still_in_range(self):
        before = compute_locctr(self.original)
        after = compute_locctr(self.new)
        before_addr, after_addr = _addresses(before), _addresses(after)
        checked = 0
        for s in self.original:
            name = _target_name(s)
            if name and _in_range(_displacement(s, before, before_addr, name)):
                checked += 1
                self.assertTrue(_in_range(_displacement(s, after, after_addr, name)),
                                f"line {s.line_number} {s.mnemonic} {s.operand}")
        self.assertGreaterEqual(checked, 2)    # J LOOP, LDA NEAR, LDA W1

    def test_address_pass_errors_after_rearranging(self):
        errors = compute_locctr(self.new).errors
        wanted = ["bad hex digit", "bad operand for RESW", "bad operand for RESB",
                  "missing operand for BYTE", "unknown instruction FOO",
                  "duplicate label FIRST", "prefix + is not allowed on CLEAR",
                  "prefix & is not allowed on ADDR", "prefix + is not allowed on ADDK",
                  "odd number of hex digits"]
        self.assertEqual(len(errors), len(wanted))
        for text in wanted:
            self.assertTrue(any(text in e for e in errors), text)


if __name__ == "__main__":
    unittest.main()
