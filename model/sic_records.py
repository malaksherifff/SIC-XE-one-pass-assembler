"""T records for SIC mode: one relocation bit per word (the classic SIC loader).

In SIC almost every instruction holds an address, so the SIC/XE rule (cut the
record right after each relocatable item) would give one record per
instruction. SIC uses the textbook scheme instead:

- the mask has 12 bits, one per 3-byte word of the record, from the LEFT:
  bit 1 (800) is the first word, bit 2 (400) the second, and so on,
- a bit is 1 when that word holds an address the loader must relocate,
- a record holds at most 10 words (30 bytes), so masks such as FFC are common,
- an item whose length is not a whole number of words (a 1-byte BYTE, a
  literal of 2 bytes) ends the record, so every word in a record stays aligned.

Records are cut as in SIC/XE otherwise: at an address gap, when full, and when
the main loop flushes (a label with pending references, a literal pool).
A correction record holds one instruction: mask 800 if it holds an address.

Example (Prog1 exercise, words at 000139...):
    T 000139 1E FFC 000000 0C0006 ...   ten words, the first ten hold addresses
"""

from model.records import MASK_NONE, MAX_RECORD_BYTES, ObjectWriter, TRecord

WORD = 3                       # bytes in one SIC word
FIRST_WORD_BIT = 0x800         # the mask bit of the first word in a record


class SicObjectWriter(ObjectWriter):
    """ObjectWriter with SIC relocation bits. `mask` passed to add() only says
    whether the item is relocatable (not MASK_NONE) or not."""

    def add(self, address: int, code: bytes, mask: int = MASK_NONE) -> None:
        if not code:
            return
        relocatable = mask != MASK_NONE
        while code:
            if self.open is not None and (self.open.end() != address
                                          or len(self.open.code) + min(len(code), WORD) > MAX_RECORD_BYTES):
                self.flush()
            if self.open is None:
                self.open = TRecord(address)
            room = MAX_RECORD_BYTES - len(self.open.code)
            part = code[:room]
            if relocatable:                     # the word this item starts in
                self.open.mask |= FIRST_WORD_BIT >> (len(self.open.code) // WORD)
            self.open.code += part
            address += len(part)
            code = code[room:]
            relocatable = False                 # a split item is relocated only once
        if len(self.open.code) % WORD:          # keep the words of a record aligned
            self.flush()
