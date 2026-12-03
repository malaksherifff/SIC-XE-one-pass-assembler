import unittest

from model.optab import DIRECTIVES, OPTAB, REGTAB, Instruction


class TestOptab(unittest.TestCase):
    def test_format_1_2_3_5_examples(self):
        self.assertEqual(OPTAB["FIX"], Instruction(0xC4, 1, 1))
        self.assertEqual(OPTAB["CLEAR"], Instruction(0xB4, 2, 2))
        self.assertEqual(OPTAB["LDA"], Instruction(0x00, 3, 3))
        self.assertEqual(OPTAB["ADDK"], Instruction(0xF8, 5, 3))
        self.assertEqual(OPTAB["SUBK"], Instruction(0xF9, 5, 3))

    def test_format_4_and_6_are_generated(self):
        self.assertEqual(OPTAB["+LDA"], Instruction(0x00, 4, 4))
        self.assertEqual(OPTAB["&LDA"], Instruction(0x00, 6, 3))
        self.assertEqual(OPTAB["+JSUB"], Instruction(0x48, 4, 4))
        self.assertEqual(OPTAB["&RSUB"], Instruction(0x4C, 6, 3))

    def test_every_format_3_has_both_prefixes_with_same_opcode(self):
        for name, ins in OPTAB.items():
            if ins.format == 3:
                self.assertEqual(OPTAB["+" + name].opcode, ins.opcode)
                self.assertEqual(OPTAB["&" + name].opcode, ins.opcode)

    def test_no_prefix_for_formats_1_2_5(self):
        for name in ("FIX", "CLEAR", "ADDK", "SUBK", "NORM", "TIXR"):
            self.assertNotIn("+" + name, OPTAB)
            self.assertNotIn("&" + name, OPTAB)

    def test_excluded_and_extra_instructions_absent(self):
        for name in ("SIO", "HIO", "TIO", "SHIFTL", "SHIFTR", "SSK"):
            self.assertNotIn(name, OPTAB)

    def test_size_matches_format(self):
        expected = {1: 1, 2: 2, 3: 3, 4: 4, 5: 3, 6: 3}
        for ins in OPTAB.values():
            self.assertEqual(ins.size, expected[ins.format])

    def test_opcode_low_two_bits_are_zero_except_format_5(self):
        for name, ins in OPTAB.items():
            if ins.format != 5:
                self.assertEqual(ins.opcode & 0b11, 0, name)

    def test_total_count(self):
        self.assertEqual(len(OPTAB), 137)

    def test_regtab(self):
        self.assertEqual(REGTAB["A"], 0)
        self.assertEqual(REGTAB["T"], 5)
        self.assertEqual(REGTAB["SW"], 9)

    def test_directives(self):
        self.assertEqual(DIRECTIVES, {"START", "END", "WORD", "BYTE", "RESW", "RESB", "LTORG"})
        self.assertNotIn("BASE", DIRECTIVES)
        self.assertNotIn("EQU", DIRECTIVES)


if __name__ == "__main__":
    unittest.main()