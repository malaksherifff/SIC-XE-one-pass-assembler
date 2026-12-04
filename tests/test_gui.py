"""Smoke tests for the GUI: build the window (hidden), load TESTFW, step through it.

Skipped automatically where Tk cannot open a window (for example on a server).
"""

import tkinter as tk
import unittest
from pathlib import Path

from view.gui import AssemblerApp

TESTFW = str(Path(__file__).resolve().parent.parent / "input" / "TESTFW.txt")
REARRANGE = str(Path(__file__).resolve().parent.parent / "input" / "TEST_REARRANGE.txt")


class TestGui(unittest.TestCase):
    def setUp(self):
        try:
            self.root = tk.Tk()
        except tk.TclError:
            self.skipTest("no display for Tk")
        self.root.withdraw()
        self.app = AssemblerApp(self.root, TESTFW)

    def tearDown(self):
        self.root.destroy()

    def _text(self, widget):
        return widget.get("1.0", "end")

    def test_loads_one_row_per_step(self):
        self.assertEqual(len(self.app.steps_tree.get_children()), len(self.app.result.steps))
        self.assertEqual(self.app.index, 0)
        self.assertEqual(len(self.app.report_tree.get_children()), 4)
        self.assertIn("TESTFW  START   0", self._text(self.app.rearranged_text))

    def test_step_shows_pending_reference_and_open_record(self):
        number = next(i for i, s in enumerate(self.app.result.steps) if "&STA" in s.source)
        self.app.go(number)
        rows = [self.app.sym_tree.item(i, "values") for i in self.app.sym_tree.get_children()]
        self.assertIn(("DONE", "----", "no", "0012"), [tuple(map(str, r)) for r in rows])
        self.assertTrue(self.app.records_text.tag_ranges("open"))

    def test_last_step_shows_whole_object_program(self):
        self.app.go(10_000)                                  # clamped to the last step
        text = self._text(self.app.records_text)
        self.assertIn("HTESTFW000000000028", text)
        self.assertIn("E000008", text)
        self.assertEqual(str(self.app.next_button.cget("state")), "disabled")

    def test_prev_and_next(self):
        self.app.go(3)
        self.app.go(self.app.index - 1)
        self.assertEqual(self.app.index, 2)
        self.assertEqual(self.app.steps_tree.selection(), ("2",))

    def test_clicking_an_error_jumps_to_its_line(self):
        self.app.open_file(REARRANGE)
        errors = list(self.app.error_list.get(0, "end"))
        position = next(i for i, e in enumerate(errors) if "unknown instruction FOO" in e)
        self.app.error_list.selection_set(position)
        self.app._on_error_selected()
        self.assertEqual(self.app.result.steps[self.app.index].line_number, 21)


if __name__ == "__main__":
    unittest.main()
