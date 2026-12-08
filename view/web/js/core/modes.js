// The three ways the app can assemble a file. "sicxe" is the assignment; the
// other two are extras (model/two_pass.py and model/sic.py).
export const MODES = {
  sicxe: {
    button: "SIC/XE", brand: "SIC/XE Assembler", note: "", heading: "One-pass SIC/XE assembler",
    toast: "Assembled as one-pass SIC/XE",
    tip: "",
  },
  twopass: {
    button: "2-pass", brand: "SIC/XE Assembler", note: "Two-pass mode", heading: "Two-pass SIC/XE assembler",
    toast: "Assembled in two passes: no dummy zeros, no corrections",
    tip: "Pass 1 only counts addresses and fills SYMTAB and LITTAB; pass 2 writes every line with the full tables, "
      + "so there are no dummy zeros and no correction records. Memory after loading is the same as one-pass.",
  },
  sic: {
    button: "SIC", brand: "SIC Assembler", note: "SIC mode", heading: "One-pass SIC assembler",
    toast: "Assembled as plain SIC",
    tip: "Plain SIC: every instruction is 3 bytes (opcode, x, 15-bit address); no formats 1, 2, 4, 5, 6; "
      + "no #, @, + or &; one relocation bit per word; memory up to 7FFF",
  },
};

export const modeOf = (state) => (MODES[state.data?.mode] ? state.data.mode : MODES[state.mode] ? state.mode : "sicxe");
