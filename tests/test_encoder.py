import unittest

from model.encoder import encode
from model.parser import parse_line
from model.tables import LiteralTable, SymbolTable


def enc(line, address=0x1000, symbols=None, placed=None):
    """Encode one source line. `symbols` maps name -> address (defined labels);
    `placed` maps literal text -> address (literals whose pool is already placed)."""
    symtab, littab = SymbolTable(), LiteralTable()
    for name, value in (symbols or {}).items():
        symtab.define(name, value)
    for text, value in (placed or {}).items():
        littab.use(text, 0, None)
        entry = littab.get(text)
        entry.address, entry.placed = value, True
    return encode(parse_line(1, line), address, symtab, littab)


class TestFormat1(unittest.TestCase):
    def test_codes(self):
        self.assertEqual(enc("         FIX").code, bytes([0xC4]))
        self.assertEqual(enc("         FLOAT").code, bytes([0xC0]))
        self.assertEqual(enc("         NORM").code, bytes([0xC8]))

    def test_not_relocatable_and_no_error(self):
        result = enc("         FIX")
        self.assertIsNone(result.error)
        self.assertFalse(result.relocatable)
        self.assertIsNone(result.undefined)

    def test_prefix_is_an_error(self):
        for line in ("         +FIX", "         &FIX"):
            result = enc(line)
            self.assertEqual(result.code, b"")
            self.assertIn("prefix", result.error)


class TestFormat2(unittest.TestCase):
    def test_two_registers(self):
        self.assertEqual(enc("         ADDR    A,S").code, bytes([0x90, 0x04]))
        self.assertEqual(enc("         RMO     S,T").code, bytes([0xAC, 0x45]))
        self.assertEqual(enc("         COMPR   A,X").code, bytes([0xA0, 0x01]))

    def test_one_register(self):
        self.assertEqual(enc("         CLEAR   X").code, bytes([0xB4, 0x10]))
        self.assertEqual(enc("         TIXR    T").code, bytes([0xB8, 0x50]))

    def test_svc(self):
        self.assertEqual(enc("         SVC     3").code, bytes([0xB0, 0x30]))

    def test_space_after_comma_is_joined_by_the_parser(self):
        self.assertEqual(enc("         ADDR    A, S").code, bytes([0x90, 0x04]))

    def test_errors_give_no_code(self):
        for line in ("         ADDR    A",          # one register missing
                     "         ADDR    A,Q",        # unknown register
                     "         CLEAR   A,X",        # too many registers
                     "         SVC     16",         # out of range
                     "         ADDR",               # no operand at all
                     "         +ADDR   A,S"):       # prefix not allowed
            result = enc(line)
            self.assertEqual(result.code, b"", line)
            self.assertIsNotNone(result.error, line)


class TestFormat5(unittest.TestCase):
    def test_spec_example(self):
        self.assertEqual(enc("         ADDK    X,5").code, bytes([0xF8, 0x10, 0x05]))

    def test_subk_and_limits(self):
        self.assertEqual(enc("         SUBK    T,255").code, bytes([0xF9, 0x50, 0xFF]))
        self.assertEqual(enc("         ADDK    A,0").code, bytes([0xF8, 0x00, 0x00]))

    def test_not_relocatable(self):
        self.assertFalse(enc("         ADDK    X,5").relocatable)

    def test_errors_give_no_code(self):
        for line in ("         ADDK    X,256",      # constant too big
                     "         ADDK    X,-1",       # negative
                     "         ADDK    F,5",        # F is not allowed
                     "         ADDK    PC,5",       # PC is not allowed
                     "         ADDK    X",          # constant missing
                     "         ADDK    X,ABC",      # not a number
                     "         +ADDK   X,5",        # prefix not allowed
                     "         &SUBK   X,5"):
            result = enc(line)
            self.assertEqual(result.code, b"", line)
            self.assertIsNotNone(result.error, line)

class TestFormat3(unittest.TestCase):
    def test_backward_label_is_pc_relative(self):
        result = enc("         LDA     BUF", 0x1000, {"BUF": 0x1010})
        self.assertEqual(result.code, bytes([0x03, 0x20, 0x0D]))      # disp = 1010 - 1003
        self.assertFalse(result.relocatable)

    def test_negative_displacement_is_twos_complement(self):
        result = enc("         J       LOOP", 0x1000, {"LOOP": 0x0FF0})
        self.assertEqual(result.code, bytes([0x3F, 0x2F, 0xED]))      # disp = -19 -> FED

    def test_immediate_number(self):
        self.assertEqual(enc("         LDA     #5").code, bytes([0x01, 0x00, 0x05]))

    def test_indirect_and_indexed(self):
        self.assertEqual(enc("         LDA     @PTR", 0x1000, {"PTR": 0x1010}).code,
                         bytes([0x02, 0x20, 0x0D]))
        self.assertEqual(enc("         STCH    BUF,X", 0x1000, {"BUF": 0x1010}).code,
                         bytes([0x57, 0xA0, 0x0D]))

    def test_forward_reference_gives_dummy_zeros_and_the_name(self):
        result = enc("         JEQ     DONE", 0x18)
        self.assertEqual(result.code, bytes([0x33, 0x20, 0x00]))
        self.assertEqual(result.undefined, "DONE")
        self.assertFalse(result.relocatable)

    def test_same_statement_encoded_again_gives_the_correction(self):
        result = enc("         JEQ     DONE", 0x18, {"DONE": 0x24})
        self.assertEqual(result.code, bytes([0x33, 0x20, 0x09]))      # from TESTFW
        self.assertIsNone(result.undefined)

    def test_literal_forward_and_placed(self):
        first = enc("         ADD     =X'01'", 0x15)
        self.assertEqual(first.code, bytes([0x1B, 0x20, 0x00]))
        self.assertEqual(first.undefined, "=X'01'")
        fixed = enc("         ADD     =X'01'", 0x15, placed={"=X'01'": 0x27})
        self.assertEqual(fixed.code, bytes([0x1B, 0x20, 0x0F]))       # from TESTFW

    def test_rsub(self):
        self.assertEqual(enc("         RSUB").code, bytes([0x4F, 0x00, 0x00]))

    def test_displacement_limits(self):
        self.assertEqual(enc("         LDA     T", 0x1000, {"T": 0x1802}).code,
                         bytes([0x03, 0x27, 0xFF]))                   # +2047
        self.assertEqual(enc("         LDA     T", 0x1000, {"T": 0x0803}).code,
                         bytes([0x03, 0x28, 0x00]))                   # -2048
        for target in (0x1803, 0x0802):                               # +2048, -2049
            result = enc("         LDA     T", 0x1000, {"T": target})
            self.assertEqual(result.code, b"")
            self.assertIn("out of range", result.error)

    def test_constant_too_big_for_the_field(self):
        self.assertIsNotNone(enc("         LDA     #5000").error)

    def test_constant_uses_all_12_bits(self):
        # b = p = 0: the field is an unsigned value 0 to 4095
        self.assertEqual(enc("         LDA     #4095").code, bytes([0x01, 0x0F, 0xFF]))
        self.assertEqual(enc("         LDA     #2048").code, bytes([0x01, 0x08, 0x00]))
        self.assertEqual(enc("         LDA     #0").code, bytes([0x01, 0x00, 0x00]))
        for line in ("         LDA     #4096", "         LDA     #-1"):
            result = enc(line)
            self.assertEqual(result.code, b"", line)
            self.assertIn("0 to 4095", result.error, line)

    def test_missing_operand_and_bad_operand(self):
        for line in ("         LDA", "         LDA     #", "         LDA     1BAD"):
            result = enc(line)
            self.assertEqual(result.code, b"", line)
            self.assertIsNotNone(result.error, line)

    def test_bad_literal_is_an_error(self):
        self.assertIsNotNone(enc("         LDA     =X'ABC'").error)

    def test_encode_never_changes_the_tables(self):
        symtab, littab = SymbolTable(), LiteralTable()
        encode(parse_line(1, "         JEQ     DONE"), 0x18, symtab, littab)
        encode(parse_line(2, "         ADD     =X'01'"), 0x1B, symtab, littab)
        self.assertIsNone(symtab.get("DONE"))
        self.assertEqual(littab.rows(), [])


class TestFormat4(unittest.TestCase):
    def test_defined_label_is_relocatable(self):
        result = enc("         +STA    RESULT", 0x0B, {"RESULT": 2})
        self.assertEqual(result.code, bytes([0x0F, 0x10, 0x00, 0x02]))   # from TESTFW
        self.assertTrue(result.relocatable)

    def test_forward_reference(self):
        result = enc("         +STA    DONE", 0x0B)
        self.assertEqual(result.code, bytes([0x0F, 0x10, 0x00, 0x00]))
        self.assertEqual(result.undefined, "DONE")
        self.assertFalse(result.relocatable)

    def test_constant_is_not_relocatable(self):
        result = enc("         +LDT    #1000")
        self.assertEqual(result.code, bytes([0x75, 0x10, 0x03, 0xE8]))
        self.assertFalse(result.relocatable)

    def test_immediate_label_is_relocatable(self):
        result = enc("         +LDA    #LEN", 0x1000, {"LEN": 0x30})
        self.assertEqual(result.code, bytes([0x01, 0x10, 0x00, 0x30]))
        self.assertTrue(result.relocatable)

    def test_indexed(self):
        self.assertEqual(enc("         +LDA    BUF,X", 0x1000, {"BUF": 0x1234}).code,
                         bytes([0x03, 0x90, 0x12, 0x34]))

    def test_placed_literal(self):
        result = enc("         +LDA    =X'01'", 0x1000, placed={"=X'01'": 0x27})
        self.assertEqual(result.code, bytes([0x03, 0x10, 0x00, 0x27]))
        self.assertTrue(result.relocatable)

    def test_rsub(self):
        self.assertEqual(enc("         +RSUB").code, bytes([0x4F, 0x10, 0x00, 0x00]))

    def test_address_too_big(self):
        self.assertIsNotNone(enc("         +LDA    #1048576").error)


class TestFormat6(unittest.TestCase):
    def test_spec_example(self):
        result = enc("         &LDA    RESULT", 0x0F, {"RESULT": 0x1000})
        self.assertEqual(result.code, bytes([0x00, 0x10, 0x00]))
        self.assertTrue(result.relocatable)

    def test_forward_reference_then_correction(self):
        first = enc("         &STA    DONE", 0x12)
        self.assertEqual(first.code, bytes([0x0C, 0x00, 0x00]))        # from TESTFW
        self.assertEqual(first.undefined, "DONE")
        self.assertFalse(first.relocatable)
        fixed = enc("         &STA    DONE", 0x12, {"DONE": 0x24})
        self.assertEqual(fixed.code, bytes([0x0C, 0x00, 0x24]))
        self.assertTrue(fixed.relocatable)

    def test_number_address(self):
        result = enc("         &LDA    4660")
        self.assertEqual(result.code, bytes([0x00, 0x12, 0x34]))
        self.assertFalse(result.relocatable)

    def test_index_immediate_indirect_are_errors(self):
        for line in ("         &LDA    #5", "         &LDA    @PTR", "         &LDA    BUF,X"):
            result = enc(line, 0x1000, {"PTR": 1, "BUF": 2})
            self.assertEqual(result.code, b"", line)
            self.assertIsNotNone(result.error, line)

    def test_address_above_ffff(self):
        result = enc("         &LDA    FAR", 0x1000, {"FAR": 0x10000})
        self.assertEqual(result.code, b"")
        self.assertIn("FFFF", result.error)


class TestDirectives(unittest.TestCase):
    def test_byte(self):
        self.assertEqual(enc("MSG      BYTE    C'OK'").code, bytes([0x4F, 0x4B]))
        self.assertEqual(enc("         BYTE    X'F1'").code, bytes([0xF1]))
        self.assertIsNotNone(enc("         BYTE    X'ABC'").error)

    def test_word_number(self):
        self.assertEqual(enc("         WORD    5").code, bytes([0, 0, 5]))
        self.assertEqual(enc("         WORD    -1").code, bytes([0xFF, 0xFF, 0xFF]))
        self.assertIsNotNone(enc("         WORD    16777216").error)

    def test_word_with_label(self):
        result = enc("PTR      WORD    RESULT", 5, {"RESULT": 2})
        self.assertEqual(result.code, bytes([0, 0, 2]))                 # from TESTFW
        self.assertTrue(result.relocatable)

    def test_word_with_forward_label(self):
        result = enc("PTR2     WORD    DONE", 0x1B)
        self.assertEqual(result.code, bytes(3))
        self.assertEqual(result.undefined, "DONE")
        self.assertFalse(result.relocatable)

    def test_word_bad_operands(self):
        for line in ("         WORD", "         WORD    #5", "         WORD    =C'A'"):
            self.assertEqual(enc(line).code, b"", line)
            self.assertIsNotNone(enc(line).error, line)

    def test_directives_without_code(self):
        for line in ("         RESW    1", "         RESB    10", "         LTORG",
                     "TESTFW   START   0", "         END     FIRST"):
            result = enc(line)
            self.assertEqual(result.code, b"", line)
            self.assertIsNone(result.error, line)

    def test_bad_reserve_count(self):
        self.assertIsNotNone(enc("         RESW    X").error)
        
if __name__ == "__main__":
    unittest.main()