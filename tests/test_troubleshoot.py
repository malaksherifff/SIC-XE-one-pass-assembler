"""Tests for controller/troubleshoot.py: every error the assembler reports gets an explanation."""

import unittest
from pathlib import Path

from controller.snapshot import snapshot_file
from controller.troubleshoot import explain

INPUT = Path(__file__).resolve().parent.parent / "input"


class TestExplain(unittest.TestCase):
    def test_format5_constant(self):
        help = explain("ADDK constant must be 0 to 255, got 300")
        self.assertEqual(help["title"], "Format 5 constant out of range")
        self.assertIn("300", help["why"])
        self.assertIn("ADDK", help["fix"])

    def test_correction_is_told_apart_from_a_plain_range_error(self):
        plain = explain("format 3 displacement 4194 is out of range (-2048 to 2047)")
        late = explain("format 3 displacement 4194 is out of range (-2048 to 2047) (correction not written)")
        self.assertEqual(plain["title"], "Displacement out of range")
        self.assertEqual(late["title"], "Correction out of range")
        self.assertIn("R4", late["rule"])

    def test_names_from_the_message_are_used_in_the_fix(self):
        self.assertIn("FOO", explain("unknown instruction FOO")["fix"])
        self.assertIn("NOWHERE", explain("undefined symbol NOWHERE")["why"])
        self.assertIn("+", explain("prefix + is not allowed on CLEAR")["fix"])

    def test_unknown_message_still_gets_an_answer(self):
        help = explain("something new")
        self.assertEqual(help["why"], "something new")
        self.assertTrue(help["fix"])


class TestEveryReportedError(unittest.TestCase):
    def test_all_errors_in_the_test_files_have_a_specific_explanation(self):
        for name in ("TEST_REARRANGE.txt", "TEST_CUSTOM.txt", "TESTFW.txt"):
            for error in snapshot_file(str(INPUT / name))["errors"]:
                with self.subTest(file=name, message=error["message"]):
                    self.assertNotEqual(error["help"]["title"], "Error")   # not the fallback


if __name__ == "__main__":
    unittest.main()
