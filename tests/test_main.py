import contextlib
import io
import tempfile
import unittest
from pathlib import Path

from main import main

INPUT = Path(__file__).resolve().parent.parent / "input"


def run_main(*args):
    """Run main() and return (exit code, console output)."""
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        code = main(list(args))
    return code, out.getvalue()


class TestMain(unittest.TestCase):
    def test_testfw_writes_the_three_files(self):
        with tempfile.TemporaryDirectory() as folder:
            code, out = run_main(str(INPUT / "TESTFW.txt"), "-o", folder)
            self.assertEqual(code, 0)
            self.assertIn("no errors", out)

            obj = Path(folder, "TESTFW_student_obj.txt").read_text(encoding="utf-8")
            expected = (INPUT / "TESTFW_expected_obj.txt").read_text(encoding="utf-8")
            self.assertEqual(obj.split(), expected.split())

            trace = Path(folder, "TESTFW_student_trace.txt").read_text(encoding="utf-8")
            self.assertTrue(trace.startswith("REARRANGEMENT REPORT"))

            rearranged = Path(folder, "TESTFW_student_rearranged.txt").read_text(encoding="utf-8")
            self.assertTrue(rearranged.startswith("TESTFW  START   0"))
            self.assertTrue(rearranged.rstrip().endswith("END     FIRST"))

    def test_errors_are_printed_with_line_numbers(self):
        with tempfile.TemporaryDirectory() as folder:
            code, out = run_main(str(INPUT / "TEST_REARRANGE.txt"), "-o", folder)
            self.assertEqual(code, 1)
            self.assertIn("line 28 (source line 21): unknown instruction FOO", out)

    def test_missing_source_file(self):
        with contextlib.redirect_stderr(io.StringIO()):
            code, _ = run_main("no_such_file.txt", "-o", tempfile.gettempdir())
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
