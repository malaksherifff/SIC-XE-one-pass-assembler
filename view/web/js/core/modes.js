// The machine and pass count are independent choices; "sicxe" is the assignment default.
export const MODES = {
  sicxe: {
    button: "One-pass SIC/XE", machine: "sicxe", passes: "one",
    brand: "SIC/XE Assembler", note: "", heading: "One-pass SIC/XE assembler",
    toast: "Assembled as one-pass SIC/XE",
    tip: "",
  },
  twopass: {
    button: "Two-pass SIC/XE", machine: "sicxe", passes: "two",
    brand: "SIC/XE Assembler", note: "Two-pass mode", heading: "Two-pass SIC/XE assembler",
    toast: "Assembled in two passes: no dummy zeros, no corrections",
    tip: "Pass 1 only counts addresses and fills SYMTAB and LITTAB; pass 2 writes every line with the full tables, "
      + "so there are no dummy zeros and no correction records. Memory after loading is the same as one-pass.",
  },
  sictwopass: {
    button: "Two-pass SIC", machine: "sic", passes: "two",
    brand: "SIC Assembler", note: "Two-pass mode", heading: "Two-pass SIC assembler",
    toast: "Assembled plain SIC in two passes",
    tip: "Pass 1 assigns SIC labels and literal addresses; pass 2 writes resolved 3-byte instructions "
      + "with SIC relocation masks and no correction records.",
  },
  sic: {
    button: "One-pass SIC", machine: "sic", passes: "one",
    brand: "SIC Assembler", note: "SIC mode", heading: "One-pass SIC assembler",
    toast: "Assembled as plain SIC",
    tip: "Plain SIC: every instruction is 3 bytes (opcode, x, 15-bit address); no formats 1, 2, 4, 5, 6; "
      + "no #, @, + or &; one relocation bit per word; memory up to 7FFF",
  },
};

export const modeOf = (state) => (MODES[state.data?.mode] ? state.data.mode : MODES[state.mode] ? state.mode : "sicxe");
