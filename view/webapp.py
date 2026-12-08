"""Desktop GUI: the HTML/CSS/JS interface in view/web, shown with pywebview.

The page asks Python for data through the Api class below. Every method returns
plain JSON (a snapshot from controller.snapshot), so the page never parses the
trace text. The assembler itself is not changed by the GUI.

    py main.py --gui input\\TESTFW.txt
"""

import tempfile
from pathlib import Path

from controller.controller import assemble_to_files
from controller.snapshot import snapshot_file

WEB = Path(__file__).parent / "web"
OUTPUT = Path(__file__).parent.parent / "output"
INPUT = Path(__file__).parent.parent / "input"
DROPPED = Path(tempfile.gettempdir()) / "sicxe-dropped"   # where a dragged-in file is saved


class Api:
    """Methods the page can call as window.pywebview.api.<name>()."""

    def __init__(self, source: str | None = None, mode="sicxe"):
        self._source = str(Path(source).resolve()) if source else None
        self._mode = _mode_name(mode)            # SIC/XE and SIC, each in one or two passes
        self._window = None   # set by run(); private so pywebview does not expose it to the page

    def initial(self):
        """Snapshot of the file the app was started with, or None."""
        return self._snapshot() if self._source else None

    def set_mode(self, mode):
        """Switches assembler modes and assembles the open file again."""
        self._mode = _mode_name(mode)
        return self._snapshot() if self._source else None

    def mode(self):
        return self._mode

    def _snapshot(self):
        return snapshot_file(self._source, sic=self._mode in ("sic", "sictwopass"),
                             two_pass=self._mode in ("twopass", "sictwopass"))

    def open_dialog(self):
        """Lets the user pick a source file; returns its snapshot, or None if cancelled."""
        import webview
        chosen = self._window.create_file_dialog(
            webview.FileDialog.OPEN, file_types=("Assembly source (*.txt;*.asm)", "All files (*.*)"))
        if not chosen:
            return None
        self._source = chosen[0]
        return self._snapshot()

    def samples(self):
        """The sample programs in input/ (not the expected object file), for the start screen."""
        files = sorted(p for p in INPUT.glob("*.txt") if "expected" not in p.stem.lower())
        return [{"name": p.name, "lines": len(p.read_text(encoding="utf-8", errors="replace").splitlines())}
                for p in files]

    def open_sample(self, name):
        """Opens input/<name>; only files listed by samples() are accepted."""
        if name not in {s["name"] for s in self.samples()}:
            return None
        self._source = str(INPUT / name)
        return self._snapshot()

    def open_text(self, name, text):
        """Assembles a file dragged into the window: its text is saved to a temp folder first."""
        DROPPED.mkdir(exist_ok=True)
        path = DROPPED / (Path(name).name or "dropped.txt")
        path.write_text(text, encoding="utf-8")
        self._source = str(path)
        return self._snapshot()

    def reassemble(self):
        """Reads the same file again (after it was edited) and returns the new snapshot."""
        return self._snapshot() if self._source else None

    def export_files(self):
        """Writes the three deliverable files to output/ and returns their paths."""
        if not self._source:
            return None
        _, paths = assemble_to_files(self._source, str(OUTPUT),
                                     self._mode in ("sic", "sictwopass"),
                                     self._mode in ("twopass", "sictwopass"))
        return [str(paths.object_file), str(paths.trace_file), str(paths.rearranged_file)]


def _mode_name(mode) -> str:
    """True/False (older calls: SIC or not) or one of the mode names."""
    if mode is True:
        return "sic"
    return mode if mode in ("sic", "twopass", "sictwopass") else "sicxe"


def run(source: str | None = None, mode="sicxe") -> None:
    import webview                              # imported here so the command line never needs it
    api = Api(source, mode)
    api._window = webview.create_window("SIC/XE Assembler", str(WEB / "index.html"), js_api=api,
                                       width=1440, height=860, min_size=(1366, 720),
                                       background_color="#0B0D12")
    webview.start(http_server=True)
