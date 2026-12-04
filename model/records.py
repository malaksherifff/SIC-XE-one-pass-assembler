"""H, T and E records and the relocation mask (R6).

The main loop hands every piece of object code to an ObjectWriter. The writer
keeps one T record "open" and decides when to cut it:
- the next item does not follow right after it (RESW/RESB gap, a correction),
- the record would go over 30 bytes,
- right after an item whose relocation bit is 1 (it holds a final address),
- when the main loop calls flush() (a label with pending references, or after a
  literal pool, before the corrections are written).

The mask counts half-bytes from the END of the record. Since a record is cut
right after its only relocatable item, the record's mask is simply that item's
mask: 01F for format 4, 00F for format 6, 03F for a WORD, 000 for the rest.

Records are written with no spaces, like TESTFW_obj.txt:
    T 000005 03 03F 000002  is written as  T0000050303F000002
"""

from dataclasses import dataclass, field

MAX_RECORD_BYTES = 30          # 1E: the most object code one T record holds

MASK_NONE = 0x000              # nothing to relocate
MASK_FORMAT4 = 0x01F           # last 5 hex digits (20-bit address)
MASK_FORMAT6 = 0x00F           # last 4 hex digits (16-bit address)
MASK_WORD = 0x03F              # all 6 hex digits of a WORD


@dataclass
class TRecord:
    start: int                                 # address of the first byte
    code: bytearray = field(default_factory=bytearray)
    mask: int = MASK_NONE

    def end(self) -> int:
        """The address right after the last byte."""
        return self.start + len(self.code)

    def text(self) -> str:
        return f"T{self.start:06X}{len(self.code):02X}{self.mask:03X}{self.code.hex().upper()}"


class ObjectWriter:
    def __init__(self, program_name: str, start_address: int) -> None:
        self.program_name = program_name
        self.start_address = start_address
        self.records: list[TRecord] = []       # finished T records, in the order produced
        self.open: TRecord | None = None       # the T record still being filled

    def add(self, address: int, code: bytes, mask: int = MASK_NONE) -> None:
        """Write one item (instruction, WORD, BYTE, literal) at `address`.

        `mask` is not MASK_NONE only for an item that holds a final address;
        the record is then cut right after it.
        """
        if not code:
            return                             # a statement with an error writes nothing
        if mask != MASK_NONE:
            # a relocatable item is at most 4 bytes, so it always fits in a new record
            if self.open is not None and (self.open.end() != address
                                          or len(self.open.code) + len(code) > MAX_RECORD_BYTES):
                self.flush()
            if self.open is None:
                self.open = TRecord(address)
            self.open.code += code
            self.open.mask = mask
            self.flush()                       # cut right after the relocatable item
            return

        # an ordinary item: may be split if it does not fit (a long BYTE)
        while code:
            if self.open is not None and (self.open.end() != address
                                          or len(self.open.code) == MAX_RECORD_BYTES):
                self.flush()
            if self.open is None:
                self.open = TRecord(address)
            room = MAX_RECORD_BYTES - len(self.open.code)
            self.open.code += code[:room]
            address += len(code[:room])
            code = code[room:]

    def correction(self, address: int, code: bytes, mask: int = MASK_NONE) -> None:
        """Write one correction record: a whole instruction at its original address.

        The main loop calls flush() first (R4), so each correction is its own record.
        """
        self.flush()
        self.add(address, code, mask)
        self.flush()

    def flush(self) -> None:
        """Close the open T record (does nothing if there is none)."""
        if self.open is not None and self.open.code:
            self.records.append(self.open)
        self.open = None

    # ---- whole object program ----

    def header(self, program_length: int) -> str:
        return f"H{self.program_name[:6]:<6}{self.start_address:06X}{program_length:06X}"

    @staticmethod
    def end_record(entry_address: int) -> str:
        return f"E{entry_address:06X}"

    def finish(self, program_length: int, entry_address: int) -> list[str]:
        """At END: flush and return every line of the object file (H, T..., E)."""
        self.flush()
        return ([self.header(program_length)]
                + [record.text() for record in self.records]
                + [self.end_record(entry_address)])

    def snapshot(self) -> list[str]:
        """Records so far, for the trace: H with length 000000, then the T records,
        and the open record marked as open."""
        lines = [self.header(0)] + [record.text() for record in self.records]
        if self.open is not None and self.open.code:
            lines.append(self.open.text() + "   (open)")
        return lines
