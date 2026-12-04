import unittest

from model.encoder import encode
from model.parser import parse_line
from model.tables import LiteralTable, SymbolTable


def enc(line, address=0x1000):
    """Encode one source line (start it with spaces so it has no label)."""
    statement = parse_line(1, line)
    return encode(statement, address, SymbolTable(), LiteralTable())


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


if __name__ == "__main__":
    unittest.main()