"""Graphical interface (bonus): shows the whole assembly instead of a trace file.

Tab "Assignment (R1-R8)" holds everything the project requires, each panel
labelled with its requirement:
- R7 Trace: one row per line of the rearranged source. Selecting a row (or
  using Prev/Next, Up/Down) shows the state after that line in the panels.
- R1 Rearrangement report and the rearranged source.
- R2 SYMTAB and LITTAB, with pending references.
- R6 Object program so far: new records in green, the open T record in orange.
- R8 Errors: click one to jump to its line.

The GUI only displays an AssemblyResult; all assembling is done by the model
through the controller. Extra (non-graded) features go in their own tabs.
"""

import sys
import tkinter as tk
import tkinter.font as tkfont
from pathlib import Path
from tkinter import filedialog, messagebox, ttk

from controller.controller import assemble, assemble_to_files

PROJECT = Path(__file__).resolve().parent.parent
MONO = ("Consolas", 10)
MONO_BOLD = ("Consolas", 10, "bold")

COLOR_ERROR = "#C62828"
COLOR_EVENT = "#1565C0"
COLOR_PENDING = "#E65100"
COLOR_NEW = "#2E7D32"
COLOR_OPEN_BG = "#FFE0B2"


CHAR_WIDTH = 8          # pixels per character of MONO; set from the real font in AssemblerApp


def _make_tree(parent, columns, height=8):
    """A Treeview with a vertical scrollbar.

    columns: (id, title, width in characters, stretch).
    """
    frame = ttk.Frame(parent)
    tree = ttk.Treeview(frame, columns=[c[0] for c in columns], show="headings",
                        height=height, selectmode="browse")
    for column, title, width, stretch in columns:
        tree.heading(column, text=title, anchor="w")
        tree.column(column, width=width * CHAR_WIDTH + 12, minwidth=3 * CHAR_WIDTH,
                    stretch=stretch, anchor="w")
    scroll = ttk.Scrollbar(frame, orient="vertical", command=tree.yview)
    tree.configure(yscrollcommand=scroll.set)
    tree.pack(side="left", fill="both", expand=True)
    scroll.pack(side="right", fill="y")
    return frame, tree


def _make_text(parent, height=6):
    """A read-only monospace Text with a vertical scrollbar."""
    frame = ttk.Frame(parent)
    text = tk.Text(frame, height=height, font=MONO, wrap="none", relief="flat",
                   borderwidth=4, state="disabled")
    scroll = ttk.Scrollbar(frame, orient="vertical", command=text.yview)
    text.configure(yscrollcommand=scroll.set)
    text.pack(side="left", fill="both", expand=True)
    scroll.pack(side="right", fill="y")
    return frame, text


def _set_text(widget: tk.Text, lines: list[tuple[str, str | None]]) -> None:
    """Replace the contents of a read-only Text. lines: (text, tag or None)."""
    widget.configure(state="normal")
    widget.delete("1.0", "end")
    for line, tag in lines:
        widget.insert("end", line + "\n", tag or ())
    widget.configure(state="disabled")


class AssemblerApp:
    def __init__(self, root: tk.Tk, source_path: str | None = None) -> None:
        self.root = root
        self.result = None
        self.source_path: str | None = None
        self.index = 0

        root.title("SIC/XE One-Pass Assembler")
        width = int(root.winfo_screenwidth() * 0.85)
        height = int(root.winfo_screenheight() * 0.85)
        root.geometry(f"{width}x{height}+{(root.winfo_screenwidth() - width) // 2}+20")
        self._style()
        self._build_toolbar()
        self.tabs = ttk.Notebook(root)
        self.tabs.pack(fill="both", expand=True, padx=8, pady=(0, 4))
        assignment = ttk.Frame(self.tabs, padding=6)
        self.tabs.add(assignment, text="  Assignment (R1–R8)  ")
        self._build_assignment(assignment)
        self.status = ttk.Label(root, text="Open a source file to start.", anchor="w", padding=(10, 2))
        self.status.pack(fill="x", side="bottom")

        if source_path:
            self.open_file(source_path)

    # ---------------------------------------------------------------- layout

    def _style(self) -> None:
        style = ttk.Style(self.root)
        if "vista" in style.theme_names():
            style.theme_use("vista")
        global CHAR_WIDTH
        mono = tkfont.Font(root=self.root, font=MONO)
        CHAR_WIDTH = mono.measure("0")
        style.configure("Treeview", font=MONO, rowheight=mono.metrics("linespace") + 6)
        style.configure("Treeview.Heading", font=("Segoe UI", 9, "bold"))
        style.configure("TLabelframe.Label", font=("Segoe UI", 10, "bold"))
        style.configure("Step.TLabel", font=("Segoe UI", 10, "bold"))

    def _build_toolbar(self) -> None:
        bar = ttk.Frame(self.root, padding=(8, 6))
        bar.pack(fill="x")
        ttk.Button(bar, text="Open…", command=self.choose_file).pack(side="left")
        self.reassemble_button = ttk.Button(bar, text="Re-assemble", command=self.reassemble,
                                            state="disabled")
        self.reassemble_button.pack(side="left", padx=(6, 0))
        self.export_button = ttk.Button(bar, text="Export deliverables…", command=self.export,
                                        state="disabled")
        self.export_button.pack(side="left", padx=(6, 0))
        self.file_label = ttk.Label(bar, text="no file", padding=(12, 0))
        self.file_label.pack(side="left")

        self.next_button = ttk.Button(bar, text="Next ▶", command=lambda: self.go(self.index + 1))
        self.next_button.pack(side="right")
        self.step_label = ttk.Label(bar, text="", style="Step.TLabel", padding=(10, 0))
        self.step_label.pack(side="right")
        self.prev_button = ttk.Button(bar, text="◀ Prev", command=lambda: self.go(self.index - 1))
        self.prev_button.pack(side="right")
        ttk.Button(bar, text="⏮", width=3, command=lambda: self.go(0)).pack(side="right", padx=(0, 6))
        ttk.Button(bar, text="⏭", width=3,
                   command=lambda: self.go(len(self.result.steps) - 1 if self.result else 0)
                   ).pack(side="right", padx=(6, 0), before=self.next_button)

    def _build_assignment(self, parent: ttk.Frame) -> None:
        columns = ttk.PanedWindow(parent, orient="horizontal")
        columns.pack(fill="both", expand=True)

        # ---- left column: trace rows, R1 ----
        left = ttk.PanedWindow(columns, orient="vertical")
        columns.add(left, weight=3)

        trace_box = ttk.LabelFrame(left, text="R7  Trace  (one row per line of the rearranged source)",
                                   padding=4)
        frame, self.steps_tree = _make_tree(trace_box, [
            ("line", "Line", 5, False), ("src", "Src", 5, False), ("loc", "LOCCTR", 7, False),
            ("stmt", "Statement", 28, True), ("code", "Object code", 16, False),
        ], height=16)
        frame.pack(fill="both", expand=True)
        self.steps_tree.tag_configure("error", foreground=COLOR_ERROR)
        self.steps_tree.tag_configure("event", foreground=COLOR_EVENT)
        self.steps_tree.bind("<<TreeviewSelect>>", self._on_step_selected)
        left.add(trace_box, weight=3)

        r1_box = ttk.LabelFrame(left, text="R1  Rearrangement", padding=4)
        r1_tabs = ttk.Notebook(r1_box)
        r1_tabs.pack(fill="both", expand=True)
        frame, self.report_tree = _make_tree(r1_tabs, [
            ("var", "Variable", 9, False), ("line", "Line", 5, False),
            ("moved", "Moved", 6, False), ("reason", "Reason", 40, True),
        ], height=6)
        self.report_tree.tag_configure("stay", foreground=COLOR_PENDING)
        r1_tabs.add(frame, text="Report")
        frame, self.rearranged_text = _make_text(r1_tabs)
        r1_tabs.add(frame, text="Rearranged source")
        left.add(r1_box, weight=2)

        # ---- right column: selected line, R2, R6, R8 ----
        right = ttk.PanedWindow(columns, orient="vertical")
        columns.add(right, weight=2)

        line_box = ttk.LabelFrame(right, text="Selected line", padding=4)
        frame, self.line_text = _make_text(line_box, height=4)
        self.line_text.configure(wrap="word")
        frame.pack(fill="both", expand=True)
        self.line_text.tag_configure("title", font=MONO_BOLD)
        self.line_text.tag_configure("error", foreground=COLOR_ERROR)
        self.line_text.tag_configure("event", foreground=COLOR_EVENT)
        right.add(line_box, weight=1)

        tables = ttk.Frame(right)
        sym_box = ttk.LabelFrame(tables, text="R2  SYMTAB", padding=4)
        frame, self.sym_tree = _make_tree(sym_box, [
            ("name", "Name", 7, False), ("addr", "Address", 7, False),
            ("def", "Defined", 7, False), ("refs", "Pending refs", 12, True),
        ], height=7)
        frame.pack(fill="both", expand=True)
        self.sym_tree.tag_configure("pending", foreground=COLOR_PENDING)
        sym_box.pack(side="left", fill="both", expand=True)
        lit_box = ttk.LabelFrame(tables, text="R2  LITTAB", padding=4)
        frame, self.lit_tree = _make_tree(lit_box, [
            ("text", "Literal", 8, False), ("len", "Len", 3, False), ("addr", "Address", 7, False),
            ("placed", "Placed", 6, False), ("refs", "Pending refs", 12, True),
        ], height=7)
        frame.pack(fill="both", expand=True)
        self.lit_tree.tag_configure("pending", foreground=COLOR_PENDING)
        lit_box.pack(side="left", fill="both", expand=True, padx=(6, 0))
        right.add(tables, weight=2)

        rec_box = ttk.LabelFrame(right, text="R6  Object program  (green = new, orange = open T record)",
                                 padding=4)
        frame, self.records_text = _make_text(rec_box, height=9)
        frame.pack(fill="both", expand=True)
        self.records_text.tag_configure("new", foreground=COLOR_NEW, font=MONO_BOLD)
        self.records_text.tag_configure("open", background=COLOR_OPEN_BG)
        right.add(rec_box, weight=2)

        err_box = ttk.LabelFrame(right, text="R8  Errors (click to jump to the line)", padding=4)
        frame = ttk.Frame(err_box)
        self.error_list = tk.Listbox(frame, font=MONO, height=4, foreground=COLOR_ERROR,
                                     activestyle="none", borderwidth=0)
        scroll = ttk.Scrollbar(frame, orient="vertical", command=self.error_list.yview)
        self.error_list.configure(yscrollcommand=scroll.set)
        self.error_list.pack(side="left", fill="both", expand=True)
        scroll.pack(side="right", fill="y")
        frame.pack(fill="both", expand=True)
        self.error_list.bind("<<ListboxSelect>>", self._on_error_selected)
        right.add(err_box, weight=1)

    # ---------------------------------------------------------------- actions

    def choose_file(self) -> None:
        path = filedialog.askopenfilename(
            title="Open assembly source", initialdir=PROJECT / "input",
            filetypes=[("Assembly source", "*.txt *.asm"), ("All files", "*.*")])
        if path:
            self.open_file(path)

    def reassemble(self) -> None:
        if self.source_path:
            self.open_file(self.source_path, keep_index=True)

    def open_file(self, path: str, keep_index: bool = False) -> None:
        try:
            result = assemble(path)
        except OSError as error:
            messagebox.showerror("Cannot open file", str(error))
            return
        self.result, self.source_path = result, path
        self.file_label.configure(text=Path(path).name)
        self.reassemble_button.configure(state="normal")
        self.export_button.configure(state="normal")
        self.status.configure(text=(
            f"Program {result.program_name or '(none)'}   ·   start {result.start_address:06X}"
            f"   ·   length {result.program_length:06X}   ·   entry {result.entry_address:06X}"
            f"   ·   {len(result.errors)} error(s)"))

        self.steps_tree.delete(*self.steps_tree.get_children())
        for number, step in enumerate(result.steps):
            tag = ("error",) if any(n.startswith("error") for n in step.notes) else \
                  ("event",) if step.notes else ()
            self.steps_tree.insert("", "end", iid=str(number), tags=tag, values=(
                number + 1, step.line_number, f"{step.address:04X}",
                step.source.strip(), step.code or "-"))

        self.report_tree.delete(*self.report_tree.get_children())
        for row in result.report:
            self.report_tree.insert("", "end", tags=() if row.moved else ("stay",), values=(
                row.label, row.line_number, "yes" if row.moved else "no",
                "" if row.moved else row.reason))
        _set_text(self.rearranged_text, [(line, None) for line in result.rearranged_source.splitlines()])

        self.error_list.delete(0, "end")
        for error in result.errors:
            self.error_list.insert("end", error)
        if not result.errors:
            self.error_list.insert("end", "no errors")
            self.error_list.itemconfigure(0, foreground=COLOR_NEW)

        index = min(self.index, len(result.steps) - 1) if keep_index else 0
        self.go(max(index, 0))

    def export(self) -> None:
        if not self.source_path:
            return
        folder = filedialog.askdirectory(title="Folder for the output files",
                                         initialdir=PROJECT / "output")
        if not folder:
            return
        try:
            _, paths = assemble_to_files(self.source_path, folder)
        except OSError as error:
            messagebox.showerror("Cannot write files", str(error))
            return
        messagebox.showinfo("Deliverables written", "\n".join(
            str(p) for p in (paths.object_file, paths.trace_file, paths.rearranged_file)))

    def go(self, index: int) -> None:
        """Select step `index` (clamped to the valid range)."""
        if not self.result or not self.result.steps:
            return
        index = max(0, min(index, len(self.result.steps) - 1))
        iid = str(index)
        self.steps_tree.selection_set(iid)
        self.steps_tree.focus(iid)
        self.steps_tree.see(iid)
        self._show_step(index)

    # ---------------------------------------------------------------- display

    def _on_step_selected(self, _event=None) -> None:
        selected = self.steps_tree.selection()
        if selected and int(selected[0]) != self.index:
            self._show_step(int(selected[0]))

    def _on_error_selected(self, _event=None) -> None:
        if not self.result or not self.error_list.curselection():
            return
        message = self.error_list.get(self.error_list.curselection()[0])
        if not message.startswith("line "):
            return
        line_number = int(message.split()[1].rstrip(":"))
        for number, step in enumerate(self.result.steps):
            if step.line_number == line_number:
                self.go(number)
                return

    def _show_step(self, index: int) -> None:
        self.index = index
        steps = self.result.steps
        step = steps[index]
        self.step_label.configure(text=f"Line {index + 1} of {len(steps)}")
        self.prev_button.configure(state="normal" if index > 0 else "disabled")
        self.next_button.configure(state="normal" if index < len(steps) - 1 else "disabled")

        lines = [(f"Line {index + 1} (source line {step.line_number})   LOCCTR {step.address:04X}"
                  f"   {step.source.strip()}", "title"),
                 (f"Object code: {step.code or '-'}", None)]
        lines += [(note, "error" if note.startswith("error") else "event") for note in step.notes]
        _set_text(self.line_text, lines)

        self.sym_tree.delete(*self.sym_tree.get_children())
        for s in step.symbols:
            self.sym_tree.insert("", "end", tags=() if s.defined else ("pending",), values=(
                s.name, "----" if s.address is None else f"{s.address:04X}",
                "yes" if s.defined else "no", " ".join(f"{a:04X}" for a in s.pending) or "-"))

        self.lit_tree.delete(*self.lit_tree.get_children())
        for e in step.literals:
            self.lit_tree.insert("", "end", tags=() if e.placed else ("pending",), values=(
                e.text, e.length, "----" if e.address is None else f"{e.address:04X}",
                "yes" if e.placed else "no", " ".join(f"{a:04X}" for a in e.pending) or "-"))

        # records: the ones finished on this line are new; the open one is marked
        before = 0 if index == 0 else sum(1 for r in steps[index - 1].records[1:]
                                          if not r.endswith("(open)"))
        lines = []
        for number, record in enumerate(step.records):
            if record.endswith("(open)"):
                tag = "open"
            elif number >= 1 + before and not record.startswith("H"):
                tag = "new"
            else:
                tag = None
            lines.append((record, tag))
        _set_text(self.records_text, lines)
        self.records_text.see("end")           # the newest records are at the bottom


def run(source_path: str | None = None) -> None:
    if sys.platform == "win32":
        try:                                   # sharp text on high-DPI screens
            import ctypes
            ctypes.windll.shcore.SetProcessDpiAwareness(1)
        except (AttributeError, OSError):
            pass
    root = tk.Tk()
    AssemblerApp(root, source_path)
    root.mainloop()


if __name__ == "__main__":
    run(str(PROJECT / "input" / "TESTFW.txt"))
