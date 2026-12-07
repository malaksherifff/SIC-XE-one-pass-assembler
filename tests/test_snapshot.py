"""Tests for the GUI's data: controller/snapshot.py and model/anatomy.py.

The GUI only shows what these return, so checking them on TESTFW checks what
the screen shows at every step.
"""

import json
import unittest
from pathlib import Path

from controller.snapshot import snapshot_file
from view.webapp import Api

ROOT = Path(__file__).resolve().parent.parent
TESTFW = str(ROOT / "input" / "TESTFW.txt")


class TestSnapshot(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.snap = snapshot_file(TESTFW)
        cls.steps = cls.snap["steps"]

    def test_is_plain_json(self):
        json.dumps(self.snap)                       # raises if anything is not JSON

    def test_program_header(self):
        self.assertEqual(self.snap["program"],
                         {"name": "TESTFW", "start": "000000", "length": "000028", "entry": "000008"})
        self.assertEqual(len(self.steps), 17)
        self.assertEqual(self.snap["errors"], [])

    def test_object_program_matches_expected_file(self):
        expected = (ROOT / "input" / "TESTFW_expected_obj.txt")
        if not expected.exists():
            self.skipTest("expected object file not present")
        lines = [l.strip() for l in expected.read_text().splitlines() if l.strip()]
        self.assertEqual(self.snap["objectProgram"], lines)

    def test_forward_reference_steps(self):
        forward = [s["line"] for s in self.steps if s["forward"]]
        self.assertEqual(forward, [8, 9, 10, 11])
        jeq = self.steps[9]
        self.assertEqual(jeq["code"], "332000")
        done = next(s for s in jeq["symbols"] if s["name"] == "DONE")
        self.assertFalse(done["defined"])
        self.assertEqual(done["pending"], ["0012", "0018"])

    def test_open_record_and_corrections(self):
        open_records = [r for r in self.steps[9]["records"] if r.get("open")]
        self.assertEqual(len(open_records), 1)
        self.assertEqual(open_records[0]["start"], "000012")
        last = self.steps[-1]["records"]
        patched_lines = [self.steps[r["patches"]]["line"] for r in last if r.get("correction")]
        self.assertEqual(sorted(patched_lines), [8, 9, 10, 11])
        self.assertEqual([r["type"] for r in last][0], "H")
        self.assertEqual([r["type"] for r in last][-1], "E")

    def test_events(self):
        types = {s["line"]: [e["type"] for e in s["events"]] for s in self.steps}
        self.assertEqual(types[15], ["resolve"])       # RSUB line: DONE defined by its label
        self.assertEqual(types[16], ["pool"])          # LTORG places =X'01'

    def test_records_relocated_digits_follow_mask(self):
        for r in self.steps[-1]["records"]:
            if r["type"] == "T":
                ones = bin(int(r["mask"], 16)).count("1")
                self.assertEqual(len(r["relocated"]), min(ones, len(r["code"])))


class TestAnatomy(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.steps = snapshot_file(TESTFW)["steps"]

    def anatomy(self, line):
        return next(s["anatomy"] for s in self.steps if s["line"] == line)

    def test_every_format_appears(self):
        kinds = {s["anatomy"]["kind"] for s in self.steps}
        for kind in ("format1", "format2", "format3", "format4", "format5", "format6",
                     "word", "byte", "directive"):
            self.assertIn(kind, kinds)

    def test_fields_add_up_to_the_code(self):
        for s in self.steps:
            a = s["anatomy"]
            if a["fields"] and s["code"]:
                bits = "".join(f["value"] for f in a["fields"])
                self.assertEqual(len(bits), len(s["code"]) * 4, s["line"])
                self.assertEqual(int(bits, 2), int(s["code"], 16), s["line"])

    def test_format3_flags(self):
        a = self.anatomy(10)                        # JEQ DONE (pending)
        flags = {f["name"]: f["value"] for f in a["fields"] if f["bits"] == 1}
        self.assertEqual(flags, {"n": "1", "i": "1", "x": "0", "b": "0", "p": "1", "e": "0"})
        self.assertIn("DONE is not known yet", a["explanation"])

    def test_relocation(self):
        self.assertTrue(self.anatomy(6)["relocatable"])       # +STA RESULT
        self.assertTrue(self.anatomy(4)["relocatable"])       # WORD RESULT
        self.assertFalse(self.anatomy(5)["relocatable"])      # LDA #5
        self.assertFalse(self.anatomy(8)["relocatable"])      # &STA DONE, still pending


class TestErrors(unittest.TestCase):
    def test_error_line_is_the_line_shown_in_the_source_panel(self):
        # the rearranger moves lines, so the file's line numbers and the trace's differ
        data = snapshot_file(str(ROOT / "input" / "TEST_REARRANGE.txt"))
        moved = [e for e in data["errors"] if e["step"] is not None and e["line"] != e["sourceLine"]]
        self.assertTrue(moved)
        for e in data["errors"]:
            if e["step"] is not None:
                self.assertEqual(e["line"], data["steps"][e["step"]]["line"])
                self.assertEqual(e["sourceLine"], data["steps"][e["step"]]["sourceLine"])


class TestApi(unittest.TestCase):
    def test_without_file(self):
        api = Api()
        self.assertIsNone(api.initial())
        self.assertIsNone(api.reassemble())
        self.assertIsNone(api.export_files())

    def test_with_file(self):
        api = Api(TESTFW)
        self.assertEqual(api.initial()["program"]["name"], "TESTFW")
        self.assertEqual(api.reassemble()["file"], api.initial()["file"])

    def test_samples_are_the_input_programs(self):
        names = [s["name"] for s in Api().samples()]
        self.assertIn("TESTFW.txt", names)
        self.assertNotIn("TESTFW_expected_obj.txt", names)

    def test_open_sample_only_opens_listed_files(self):
        api = Api()
        self.assertEqual(api.open_sample("TESTFW.txt")["program"]["name"], "TESTFW")
        self.assertIsNone(api.open_sample("../main.py"))

    def test_open_text_assembles_a_dropped_file(self):
        api = Api()
        data = api.open_text("sub/dropped.txt", Path(TESTFW).read_text(encoding="utf-8"))
        self.assertEqual(data["file"], "dropped.txt")
        self.assertEqual(api.reassemble()["program"]["name"], "TESTFW")   # re-assemble uses the saved copy


if __name__ == "__main__":
    unittest.main()
