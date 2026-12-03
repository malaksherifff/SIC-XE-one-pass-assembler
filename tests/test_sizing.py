import unittest

from model.parser import parse_line
from model.sizing import (
    constant_bytes,
    constant_size,
    literal_size,
    split_constant,
    statement_size,
)


def size_of(line: str) -> tuple[int, str | None]:
    """Parse one line and return its (size, error)."""
    return statement_size(parse_line(1, line))


class TestInstructionSizes(unittest.TestCase):
    def test_each_format(self):
        self.assertEqual(size_of("   FIX"), (1, None))
        self.assertEqual(size_of("   CLEAR  X"), (2, None))
        self.assertEqual(size_of("   STL    RETADR"), (3, None))
        self.assertEqual(size_of("   +JSUB  RDREC"), (4, None))
        self.assertEqual(size_of("   ADDK   X,5"), (3, None))
        self.assertEqual(size_of("   &LDA   LENGTH"), (3, None))

    def test_rsub(self):
        self.assertEqual(size_of("   RSUB"), (3, None))


class TestDirectiveSizes(unittest.TestCase):
    def test_zero_size_directives(self):
        self.assertEqual(size_of("COPY START 1000"), (0, None))
        self.assertEqual(size_of("   END   FIRST"), (0, None))
        self.assertEqual(size_of("   LTORG"), (0, None))

    def test_word(self):
        self.assertEqual(size_of("THREE WORD 3"), (3, None))
        self.assertEqual(size_of("PTR   WORD BUFFER"), (3, None))

    def test_resw(self):
        self.assertEqual(size_of("A RESW 1"), (3, None))
        self.assertEqual(size_of("A RESW 5"), (15, None))

    def test_resb(self):
        self.assertEqual(size_of("B RESB 64"), (64, None))
        self.assertEqual(size_of("B RESB 4096"), (4096, None))

    def test_byte(self):
        self.assertEqual(size_of("M BYTE C'EOF'"), (3, None))
        self.assertEqual(size_of("M BYTE C'HELLO WORLD'"), (11, None))
        self.assertEqual(size_of("H BYTE X'F1'"), (1, None))
        self.assertEqual(size_of("H BYTE X'F1A2'"), (2, None))


class TestSizeErrors(unittest.TestCase):
    def test_prefix_on_format_1_2_5(self):
        size, error = size_of("   +CLEAR X")
        self.assertEqual(size, 2)
        self.assertIsNotNone(error)
        size, error = size_of("   &FIX")
        self.assertEqual(size, 1)
        self.assertIsNotNone(error)
        size, error = size_of("   +ADDK X,5")
        self.assertEqual(size, 3)
        self.assertIsNotNone(error)

    def test_unknown_instruction(self):
        size, error = size_of("   LDAA VALUE")
        self.assertEqual(size, 0)
        self.assertIn("unknown instruction", error)

    def test_double_prefix_is_unknown(self):
        size, error = size_of("   ++LDA VALUE")
        self.assertEqual(size, 0)
        self.assertIsNotNone(error)

    def test_label_only_line(self):
        size, error = size_of("LOOP")
        self.assertEqual(size, 0)
        self.assertIsNotNone(error)

    def test_bad_resw_resb_operands(self):
        for line in ("A RESW abc", "A RESW -1", "A RESB 1.5", "A RESB", "A RESW"):
            size, error = size_of(line)
            self.assertEqual(size, 0, line)
            self.assertIsNotNone(error, line)

    def test_odd_hex_digits(self):
        size, error = size_of("H BYTE X'ABC'")
        self.assertEqual(size, 2)
        self.assertIn("odd number", error)

    def test_bad_hex_digit(self):
        size, error = size_of("H BYTE X'GG'")
        self.assertEqual(size, 1)
        self.assertIsNotNone(error)

    def test_bad_byte_operands(self):
        for line in ("M BYTE", "M BYTE ABC", "M BYTE C''", "M BYTE X''"):
            size, error = size_of(line)
            self.assertEqual(size, 0, line)
            self.assertIsNotNone(error, line)

    def test_word_list_is_not_checked_here(self):
        # The operand check for WORD happens later, in the encoder.
        self.assertEqual(size_of("W WORD 3,4,70"), (3, None))


class TestConstants(unittest.TestCase):
    def test_split_constant(self):
        self.assertEqual(split_constant("C'EOF'"), ("C", "EOF"))
        self.assertEqual(split_constant("X'F1'"), ("X", "F1"))
        self.assertEqual(split_constant("c'ab'"), ("C", "ab"))
        self.assertIsNone(split_constant("EOF"))
        self.assertIsNone(split_constant("C'"))

    def test_constant_bytes(self):
        self.assertEqual(constant_bytes("C'EOF'"), bytes([0x45, 0x4F, 0x46]))
        self.assertEqual(constant_bytes("X'F1'"), bytes([0xF1]))
        self.assertEqual(constant_bytes("X'F1A2'"), bytes([0xF1, 0xA2]))

    def test_constant_size(self):
        self.assertEqual(constant_size("C'EOF'"), (3, None))
        self.assertEqual(constant_size("X'05'"), (1, None))

    def test_literal_size(self):
        self.assertEqual(literal_size("=C'EOF'"), (3, None))
        self.assertEqual(literal_size("=X'05'"), (1, None))
        size, error = literal_size("=X'0'")
        self.assertEqual(size, 1)
        self.assertIsNotNone(error)
        size, error = literal_size("C'EOF'")
        self.assertIsNotNone(error)


if __name__ == "__main__":
    unittest.main()
