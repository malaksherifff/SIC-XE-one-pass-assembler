import unittest

from model.tables import LiteralTable, SymbolTable


class TestSymbolTable(unittest.TestCase):
    def test_defined_name_returns_its_address(self):
        table = SymbolTable()
        table.define("A", 0x1000)
        self.assertEqual(table.use("A", 0x2000, "stmt"), 0x1000)

    def test_unknown_name_is_added_as_undefined(self):
        table = SymbolTable()
        self.assertIsNone(table.use("B", 0x100, "stmt"))
        symbol = table.get("B")
        self.assertFalse(symbol.defined)
        self.assertIsNone(symbol.address)

    def test_defining_a_name_used_before(self):
        table = SymbolTable()
        table.use("B", 0x100, "stmt")
        self.assertIsNotNone(table.define("B", 0x2000))
        self.assertTrue(table.is_defined("B"))
        self.assertEqual(table.use("B", 0x200, "stmt"), 0x2000)

    def test_duplicate_label_returns_none_and_keeps_first_address(self):
        table = SymbolTable()
        self.assertEqual(table.define("A", 5), [])
        self.assertIsNone(table.define("A", 9))
        self.assertEqual(table.get("A").address, 5)

    def test_get_unknown_name(self):
        self.assertIsNone(SymbolTable().get("NOPE"))
        self.assertFalse(SymbolTable().is_defined("NOPE"))

    def test_undefined_names_at_end(self):
        table = SymbolTable()
        table.use("X", 0x100, "s1")
        table.use("Y", 0x103, "s2")
        table.define("Y", 9)
        self.assertEqual(table.undefined_names(), ["X"])

    def test_rows_keep_first_appearance_order(self):
        table = SymbolTable()
        table.use("B", 0x100, "s")
        table.define("A", 1)
        table.define("B", 2)
        self.assertEqual([s.name for s in table.rows()], ["B", "A"])

    # ---- forward-reference lists ----
    def test_references_are_kept_oldest_first(self):
        table = SymbolTable()
        table.use("X", 0x1000, "s1")
        table.use("X", 0x1003, "s2")
        refs = table.get("X").references
        self.assertEqual([(r.address, r.statement) for r in refs],
                         [(0x1000, "s1"), (0x1003, "s2")])

    def test_define_returns_references_and_empties_the_list(self):
        table = SymbolTable()
        table.use("X", 0x1000, "s1")
        table.use("X", 0x1003, "s2")
        refs = table.define("X", 0x2000)
        self.assertEqual([(r.address, r.statement) for r in refs],
                         [(0x1000, "s1"), (0x1003, "s2")])
        self.assertEqual(table.get("X").references, [])

    def test_define_without_earlier_use_returns_empty_list(self):
        self.assertEqual(SymbolTable().define("X", 0x2000), [])

    def test_use_after_define_adds_no_reference(self):
        table = SymbolTable()
        table.define("X", 0x2000)
        table.use("X", 0x1000, "s")
        self.assertEqual(table.get("X").references, [])


class TestLiteralTable(unittest.TestCase):
    def test_first_use_creates_entry_with_length(self):
        table = LiteralTable()
        self.assertIsNone(table.use("=C'EOF'", 0x100, "s"))
        entry = table.get("=C'EOF'")
        self.assertEqual(entry.length, 3)
        self.assertFalse(entry.placed)
        self.assertIsNone(entry.address)

    def test_same_text_is_one_entry(self):
        table = LiteralTable()
        table.use("=C'EOF'", 0x100, "s1")
        table.use("=C'EOF'", 0x103, "s2")
        self.assertEqual(len(table.rows()), 1)

    def test_place_pool_in_first_use_order(self):
        table = LiteralTable()
        table.use("=X'05'", 0x100, "s1")
        table.use("=C'EOF'", 0x103, "s2")
        placed, locctr = table.place_pool(0x1050)
        self.assertEqual([(e.text, e.address) for e in placed],
                         [("=X'05'", 0x1050), ("=C'EOF'", 0x1051)])
        self.assertEqual(locctr, 0x1054)
        self.assertTrue(all(e.placed for e in placed))

    def test_use_after_pool_is_backward(self):
        table = LiteralTable()
        table.use("=C'EOF'", 0x100, "s1")
        table.place_pool(0x2000)
        self.assertEqual(table.use("=C'EOF'", 0x200, "s2"), 0x2000)

    def test_second_pool_only_places_new_literals(self):
        table = LiteralTable()
        table.use("=C'A'", 0x100, "s1")
        table.place_pool(0x100)
        table.use("=C'B'", 0x103, "s2")
        placed, locctr = table.place_pool(0x200)
        self.assertEqual([e.text for e in placed], ["=C'B'"])
        self.assertEqual(locctr, 0x201)

    def test_empty_pool(self):
        placed, locctr = LiteralTable().place_pool(0x300)
        self.assertEqual((placed, locctr), ([], 0x300))

    def test_pool_data_bytes(self):
        table = LiteralTable()
        table.use("=C'EOF'", 0x100, "s1")
        table.use("=X'05'", 0x103, "s2")
        self.assertEqual(table.get("=C'EOF'").data(), b"EOF")
        self.assertEqual(table.get("=X'05'").data(), b"\x05")

    def test_bad_literal_keeps_error(self):
        table = LiteralTable()
        table.use("=X'ABC'", 0x100, "s")
        self.assertIsNotNone(table.get("=X'ABC'").error)

    def test_literal_references_in_order_across_uses(self):
        table = LiteralTable()
        table.use("=C'EOF'", 0x100, "s1")
        table.use("=C'EOF'", 0x106, "s2")
        refs = table.get("=C'EOF'").references
        self.assertEqual([(r.address, r.statement) for r in refs],
                         [(0x100, "s1"), (0x106, "s2")])

    def test_use_after_pool_adds_no_reference(self):
        table = LiteralTable()
        table.use("=C'EOF'", 0x100, "s1")
        table.place_pool(0x2000)
        table.use("=C'EOF'", 0x200, "s2")
        self.assertEqual(len(table.get("=C'EOF'").references), 1)


if __name__ == "__main__":
    unittest.main()