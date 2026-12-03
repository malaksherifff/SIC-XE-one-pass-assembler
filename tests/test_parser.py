import os
import tempfile
import unittest

from model.parser import Statement, parse_file, parse_line, parse_source


class TestParseLine(unittest.TestCase):
    def test_line_with_label(self):
        s = parse_line(5, "ENDFIL  LDA     =C'EOF'")
        self.assertEqual(s.label, "ENDFIL")
        self.assertEqual(s.mnemonic, "LDA")
        self.assertEqual(s.operand, "=C'EOF'")
        self.assertEqual(s.line_number, 5)

    def test_line_without_label(self):
        s = parse_line(1, "        STA     LENGTH")
        self.assertIsNone(s.label)
        self.assertEqual(s.mnemonic, "STA")
        self.assertEqual(s.operand, "LENGTH")

    def test_start_line(self):
        s = parse_line(1, "COPY    START   1000")
        self.assertEqual((s.label, s.mnemonic, s.operand), ("COPY", "START", "1000"))

    def test_blank_and_comment_lines_are_skipped(self):
        self.assertIsNone(parse_line(1, ""))
        self.assertIsNone(parse_line(1, "     "))
        self.assertIsNone(parse_line(1, ". MAIN PROGRAM"))
        self.assertIsNone(parse_line(1, "     . indented comment"))

    def test_no_operand_instruction(self):
        s = parse_line(1, "        RSUB")
        self.assertEqual(s.mnemonic, "RSUB")
        self.assertIsNone(s.operand)

    def test_no_operand_instruction_followed_by_comment(self):
        s = parse_line(1, "        RSUB    RETURN TO CALLER")
        self.assertIsNone(s.operand)
        self.assertEqual(s.comment, "RETURN TO CALLER")

    def test_ltorg_has_no_operand(self):
        s = parse_line(1, "        LTORG")
        self.assertEqual(s.mnemonic, "LTORG")
        self.assertIsNone(s.operand)

    def test_prefixes_are_kept(self):
        self.assertEqual(parse_line(1, "  +JSUB  RDREC").mnemonic, "+JSUB")
        self.assertEqual(parse_line(1, "  &LDA   LENGTH").mnemonic, "&LDA")

    def test_prefixed_no_operand_instruction(self):
        s = parse_line(1, "  +RSUB   SOME COMMENT")
        self.assertIsNone(s.operand)

    def test_mnemonic_is_made_uppercase(self):
        self.assertEqual(parse_line(1, "   lda   #5").mnemonic, "LDA")

    def test_spaces_inside_quotes_are_kept(self):
        s = parse_line(1, "MESSAGE BYTE    C'HELLO WORLD'")
        self.assertEqual(s.operand, "C'HELLO WORLD'")

    def test_quoted_operand_then_comment(self):
        s = parse_line(1, "MESSAGE BYTE    C'HI THERE'   GREETING TEXT")
        self.assertEqual(s.operand, "C'HI THERE'")
        self.assertEqual(s.comment, "GREETING TEXT")

    def test_hex_and_literal_operands(self):
        self.assertEqual(parse_line(1, "HEXVAL  BYTE    X'F1'").operand, "X'F1'")
        self.assertEqual(parse_line(1, "   LDA   =X'05'").operand, "=X'05'")

    def test_addressing_symbols_stay_in_operand(self):
        self.assertEqual(parse_line(1, "   LDA   #5").operand, "#5")
        self.assertEqual(parse_line(1, "   LDA   @PTR").operand, "@PTR")
        self.assertEqual(parse_line(1, "   LDCH  BUFFER,X").operand, "BUFFER,X")

    def test_space_after_comma_is_joined(self):
        self.assertEqual(parse_line(1, "   COMPR  A, S").operand, "A,S")
        self.assertEqual(parse_line(1, "   COMPR  A ,S").operand, "A,S")
        self.assertEqual(parse_line(1, "   ADDK   X,5   NOTE").operand, "X,5")

    def test_comment_after_operand(self):
        s = parse_line(1, "   ADDK    X,5     SET COUNTER")
        self.assertEqual(s.operand, "X,5")
        self.assertEqual(s.comment, "SET COUNTER")

    def test_tabs_work_like_spaces(self):
        s = parse_line(1, "LOOP\tJEQ\tENDFIL")
        self.assertEqual((s.label, s.mnemonic, s.operand), ("LOOP", "JEQ", "ENDFIL"))
        s = parse_line(1, "\tSTA\tLENGTH")
        self.assertIsNone(s.label)

    def test_label_only_line_does_not_crash(self):
        s = parse_line(1, "LOOP")
        self.assertEqual(s.label, "LOOP")
        self.assertEqual(s.mnemonic, "")
        self.assertIsNone(s.operand)

    def test_unknown_mnemonic_is_not_a_label(self):
        s = parse_line(1, "        LDAA    VALUE")
        self.assertIsNone(s.label)
        self.assertEqual(s.mnemonic, "LDAA")

    def test_raw_line_is_kept(self):
        s = parse_line(1, "FIRST   STL     RETADR\r\n")
        self.assertEqual(s.raw_line, "FIRST   STL     RETADR")
        self.assertEqual(s.operand, "RETADR")


class TestParseSource(unittest.TestCase):
    def test_line_numbers_count_skipped_lines(self):
        text = "COPY START 1000\n\n. comment\n   LDA   #5\n   END\n"
        result = parse_source(text)
        self.assertEqual([s.line_number for s in result], [1, 4, 5])
        self.assertEqual([s.mnemonic for s in result], ["START", "LDA", "END"])

    def test_empty_text(self):
        self.assertEqual(parse_source(""), [])

    def test_parse_file(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "prog.txt")
            with open(path, "w", encoding="utf-8") as f:
                f.write("COPY    START   1000\n        RSUB\n        END\n")
            result = parse_file(path)
        self.assertEqual(len(result), 3)
        self.assertEqual(result[0].label, "COPY")


if __name__ == "__main__":
    unittest.main()