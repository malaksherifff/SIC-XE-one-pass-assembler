"""Connects the assembler (model) to the user: the command line now, the GUI later.

assemble_to_files() runs the whole assembler on one source file and writes the
three required output files next to each other:
    <NAME>_student_obj.txt         the object program (H, T, E)
    <NAME>_student_trace.txt       the trace (R7)
    <NAME>_student_rearranged.txt  the rearranged source (R1)
where NAME is the source file name without its extension (TESTFW.txt -> TESTFW).
"""

from dataclasses import dataclass
from pathlib import Path

from model.assembler import AssemblyResult, assemble_file
from model.two_pass import assemble_file_two_pass
from model.trace import save_trace


@dataclass
class OutputFiles:
    object_file: Path
    trace_file: Path
    rearranged_file: Path


def output_paths(source_path: str, output_dir: str) -> OutputFiles:
    name = Path(source_path).stem
    folder = Path(output_dir)
    return OutputFiles(folder / f"{name}_student_obj.txt",
                       folder / f"{name}_student_trace.txt",
                       folder / f"{name}_student_rearranged.txt")


def assemble(source_path: str, sic: bool = False, two_pass: bool = False) -> AssemblyResult:
    """Assemble a file without writing anything (used by the GUI).
    sic=True: plain SIC (model/sic.py). two_pass=True: SIC/XE in two passes (model/two_pass.py)."""
    if two_pass:
        return assemble_file_two_pass(source_path)
    return assemble_file(source_path, sic)


def assemble_to_files(source_path: str, output_dir: str,
                      sic: bool = False, two_pass: bool = False) -> tuple[AssemblyResult, OutputFiles]:
    """Assemble `source_path` and write the three output files into `output_dir`.
    sic=True assembles for plain SIC instead of SIC/XE (see model/sic.py);
    two_pass=True assembles SIC/XE in two passes (see model/two_pass.py)."""
    result = assemble(source_path, sic, two_pass)
    paths = output_paths(source_path, output_dir)
    paths.object_file.parent.mkdir(parents=True, exist_ok=True)
    paths.object_file.write_text("\n".join(result.object_lines) + "\n", encoding="utf-8")
    save_trace(result, str(paths.trace_file))
    paths.rearranged_file.write_text(result.rearranged_source, encoding="utf-8")
    return result, paths
