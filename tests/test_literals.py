import unittest

from model.literals import is_literal, place_pool
from model.tables import LiteralTable


class TestLiterals(unittest.TestCase):
    def test_is_literal(self):
        self.assertTrue(is_literal("=C'EOF'"))
        self.assertTrue(is_literal("=X'05'"))
        self.assertFalse(is_literal("BUFFER"))
        self.assertFalse(is_literal("#5"))
        self.assertFalse(is_literal(None))

    def test_empty_pool(self):
        items, locctr = place_pool(LiteralTable(), 0x1000)
        self.assertEqual((items, locctr), ([], 0x1000))

    def test_pool_bytes_addresses_and_new_locctr(self):
        table = LiteralTable()
        table.use("=C'EOF'", 0x100, "s1")
        table.use("=X'05'", 0x103, "s2")
        items, locctr = place_pool(table, 0x2000)
        self.assertEqual([(i.text, i.address, i.data) for i in items],
                         [("=C'EOF'", 0x2000, b"EOF"), ("=X'05'", 0x2003, b"\x05")])
        self.assertEqual(locctr, 0x2004)

    def test_second_pool_has_only_new_literals(self):
        table = LiteralTable()
        table.use("=C'A'",0x100, "s1")
        place_pool(table, 0x2000)
        table.use("=C'B'", 0x103, "s2")
        items, locctr = place_pool(table, 0x3000)
        self.assertEqual([i.text for i in items], ["=C'B'"])
        self.assertEqual(locctr, 0x3001)

    def test_bad_literal_has_no_data_but_still_takes_space(self):
        table = LiteralTable()
        table.use("=X'ABC'", 0x100, "s")
        items, locctr = place_pool(table, 0x2000)
        self.assertIsNone(items[0].data)
        self.assertIsNotNone(items[0].error)
        self.assertEqual(locctr, 0x2002)

    def test_pool_items_carry_references_and_empty_the_entry(self):
        table = LiteralTable()
        table.use("=C'EOF'", 0x100, "s1")
        table.use("=C'EOF'", 0x106, "s2")
        items, _ = place_pool(table, 0x2000)
        self.assertEqual([(r.address, r.statement) for r in items[0].references],
                         [(0x100, "s1"), (0x106, "s2")])
        self.assertEqual(table.get("=C'EOF'").references, [])

if __name__ == "__main__":
    unittest.main()
