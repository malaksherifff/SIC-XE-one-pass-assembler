import unittest

from model.operands import MemoryOperand, parse_memory_operand


def ok(text):
    operand, error = parse_memory_operand(text)
    assert error is None, error
    return operand


class TestMemoryOperand(unittest.TestCase):
    def test_plain_symbol(self):
        self.assertEqual(ok("BUF"), MemoryOperand("simple", False, "symbol", name="BUF"))

    def test_indexed_symbol(self):
        self.assertEqual(ok("BUF,X"), MemoryOperand("simple", True, "symbol", name="BUF"))

    def test_immediate_number(self):
        self.assertEqual(ok("#1000"), MemoryOperand("immediate", False, "number", number=1000))

    def test_immediate_symbol(self):
        self.assertEqual(ok("#LEN"), MemoryOperand("immediate", False, "symbol", name="LEN"))

    def test_indirect_symbol(self):
        self.assertEqual(ok("@PTR"), MemoryOperand("indirect", False, "symbol", name="PTR"))

    def test_negative_number(self):
        self.assertEqual(ok("#-5").number, -5)

    def test_plain_number(self):
        self.assertEqual(ok("4096"), MemoryOperand("simple", False, "number", number=4096))

    def test_literal(self):
        self.assertEqual(ok("=C'EOF'"), MemoryOperand("simple", False, "literal", name="=C'EOF'"))

    def test_literal_with_comma_inside_is_not_indexing(self):
        self.assertEqual(ok("=C'A,X'").indexed, False)

    def test_lowercase_x_index(self):
        self.assertTrue(ok("BUF,x").indexed)

    def test_errors(self):
        for bad in [None, "", "#", "@", ",X", "#BUF,X", "@BUF,X", "#=C'A'", "1BAD", "A+B"]:
            operand, error = parse_memory_operand(bad)
            self.assertIsNone(operand, bad)
            self.assertIsNotNone(error, bad)


if __name__ == "__main__":
    unittest.main()