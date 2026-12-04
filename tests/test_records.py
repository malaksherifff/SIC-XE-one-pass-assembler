import unittest
from pathlib import Path

from model.records import (MASK_FORMAT4, MASK_FORMAT6, MASK_NONE, MASK_WORD,
                           ObjectWriter)

EXPECTED_TESTFW = Path(__file__).resolve().parent.parent / "input" / "TESTFW_expected_obj.txt"


def h(text: str) -> bytes:
    return bytes.fromhex(text)


class TestRecordText(unittest.TestCase):
    def test_header_pads_name_and_has_no_spaces(self):
        writer = ObjectWriter("COPY", 0x1000)
        self.assertEqual(writer.header(0xCA), "HCOPY  0010000000CA")

    def test_long_name_is_cut_to_six(self):
        self.assertEqual(ObjectWriter("PROGRAMX", 0).header(1), "HPROGRA000000000001")

    def test_end_record(self):
        self.assertEqual(ObjectWriter.end_record(8), "E000008")

    def test_t_record_fields(self):
        writer = ObjectWriter("P", 0)
        writer.add(0x5, h("000002"), MASK_WORD)
        self.assertEqual(writer.records[0].text(), "T0000050303F000002")


class TestCutting(unittest.TestCase):
    def test_contiguous_items_share_a_record(self):
        writer = ObjectWriter("P", 0)
        writer.add(0x0, h("C0"))
        writer.add(0x1, h("B410"))
        writer.flush()
        self.assertEqual([r.text() for r in writer.records], ["T00000003000C0B410"])

    def test_gap_starts_a_new_record(self):          # RESW / RESB leave a gap
        writer = ObjectWriter("P", 0)
        writer.add(0x0, h("4F4B"))
        writer.add(0x5, h("C0"))
        writer.flush()
        self.assertEqual([r.text() for r in writer.records],
                         ["T000000020004F4B", "T00000501000C0"])

    def test_cut_right_after_relocatable_item(self):
        writer = ObjectWriter("P", 0x1003)
        writer.add(0x1003, h("010005"))
        writer.add(0x1006, h("0F100000"))            # dummy zeros: mask 000, no cut
        writer.add(0x100A, h("0F101000"), MASK_FORMAT4)
        writer.add(0x100E, h("C0"))
        writer.flush()
        self.assertEqual([r.text() for r in writer.records],
                         ["T0010030B01F0100050F1000000F101000",   # the PDF's example
                          "T00100E01000C0"])

    def test_thirty_byte_limit(self):
        writer = ObjectWriter("P", 0)
        for i in range(11):                          # 11 x 3 = 33 bytes
            writer.add(3 * i, h("4F0000"))
        writer.flush()
        self.assertEqual(len(writer.records[0].code), 30)
        self.assertEqual(writer.records[1].start, 30)
        self.assertEqual(len(writer.records[1].code), 3)

    def test_relocatable_item_that_does_not_fit_starts_a_new_record(self):
        writer = ObjectWriter("P", 0)
        writer.add(0, bytes(28))
        writer.add(28, h("0F101000"), MASK_FORMAT4)
        self.assertEqual([len(r.code) for r in writer.records], [28, 4])
        self.assertEqual(writer.records[1].mask, MASK_FORMAT4)

    def test_long_byte_constant_is_split(self):
        writer = ObjectWriter("P", 0)
        writer.add(0, bytes(40))
        writer.flush()
        self.assertEqual([(r.start, len(r.code)) for r in writer.records], [(0, 30), (30, 10)])

    def test_empty_code_writes_nothing(self):    # a statement with an error
        writer = ObjectWriter("P", 0)
        writer.add(0, b"")
        writer.flush()
        self.assertEqual(writer.records, [])

    def test_flush_with_nothing_open(self):
        writer = ObjectWriter("P", 0)
        writer.flush()
        self.assertEqual(writer.records, [])

    def test_correction_is_its_own_record(self):
        writer = ObjectWriter("P", 0)
        writer.add(0x12, h("0C0000"))
        writer.correction(0x12, h("0C0024"), MASK_FORMAT6)
        writer.correction(0x18, h("332009"))
        self.assertEqual([r.text() for r in writer.records],
                         ["T000012030000C0000", "T0000120300F0C0024", "T00001803000332009"])
        self.assertIsNone(writer.open)


class TestSnapshot(unittest.TestCase):
    def test_open_record_is_marked_and_length_is_zero(self):
        writer = ObjectWriter("TESTFW", 0)
        writer.add(0, h("4F4B"))
        self.assertEqual(writer.snapshot(),
                         ["HTESTFW000000000000", "T000000020004F4B   (open)"])


class TestTESTFW(unittest.TestCase):
    """Replay TESTFW.txt in the order the main loop will, with the bytes the
    encoder will produce, and compare with the instructor's object file."""

    def test_matches_expected_object_file(self):
        w = ObjectWriter("TESTFW", 0)
        w.add(0x00, h("4F4B"))                       # MSG     BYTE C'OK'
        #                                              RESULT  RESW 1 (gap)
        w.add(0x05, h("000002"), MASK_WORD)          # PTR     WORD RESULT
        w.add(0x08, h("010005"))                     # FIRST   LDA  #5
        w.add(0x0B, h("0F100002"), MASK_FORMAT4)     #         +STA RESULT
        w.add(0x0F, h("000002"), MASK_FORMAT6)       #         &LDA RESULT
        w.add(0x12, h("0C0000"))                     #         &STA DONE      (dummy)
        w.add(0x15, h("1B2000"))                     #         ADD  =X'01'    (dummy)
        w.add(0x18, h("332000"))                     #         JEQ  DONE      (dummy)
        w.add(0x1B, h("000000"))                     # PTR2    WORD DONE      (dummy)
        w.add(0x1E, h("C0"))                         #         FLOAT
        w.add(0x1F, h("B410"))                       #         CLEAR X
        w.add(0x21, h("F81005"))                     #         ADDK X,5
        w.flush()                                    # DONE defined -> corrections
        w.correction(0x12, h("0C0024"), MASK_FORMAT6)
        w.correction(0x18, h("332009"), MASK_NONE)
        w.correction(0x1B, h("000024"), MASK_WORD)
        w.add(0x24, h("4F0000"))                     # DONE    RSUB
        w.add(0x27, h("01"))                         #         LTORG: pool =X'01'
        w.flush()                                    # pool placed -> corrections
        w.correction(0x15, h("1B200F"), MASK_NONE)
        lines = w.finish(program_length=0x28, entry_address=0x08)

        expected = EXPECTED_TESTFW.read_text().split()
        self.assertEqual(lines, expected)


if __name__ == "__main__":
    unittest.main()
