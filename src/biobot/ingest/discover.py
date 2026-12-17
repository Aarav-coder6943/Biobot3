"""Find the source files and sort them out. Nothing is opened or parsed here:
only names and folders are read, so this stage is quick to test and cannot fail on a bad PDF.

    data/raw/<subject>/          Cambridge PDFs, question papers and mark schemes together,
                                 e.g. 9700_s22_qp_22.pdf and 9700_s22_ms_22.pdf, any subfolders
    data/notes/<subject>/        your own revision notes (PDF)
    data/synthetic/<set>/pdfs/   generated practice papers, read only when INCLUDE_SYNTHETIC=true

A file is classified by its name first and its folder second. Anything that cannot be
used is skipped with a warning that says why, and one bad file never stops the others.
A compilation (a question paper with any other name) is taken as a question paper.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path

from ..config import Settings
from ..models import AnyCode, DocKind, PaperType, Subject, parse_code

# "mark scheme", "markscheme", or "ms" standing alone: a mark scheme that is not named like one.
_LOOKS_LIKE_MS = re.compile(r"mark[\s_-]*scheme|(?:^|[\s_-])ms(?:$|[\s_-])", re.IGNORECASE)
_JUNK_DIRS = {"__MACOSX"}

@dataclass(frozen=True)
class SourceFile:
    path: Path
    kind: DocKind
    subject: Subject                 # from the code in the name, else from the folder
    paper_type: PaperType | None     # None for notes and for compilations
    code: AnyCode | None             # None for notes and for compilations
    synthetic: bool = False

    @property
    def doc_id(self) -> str:
        """The id the rest of the pipeline uses; equals Paper.paper_id for the same file."""
        return self.code.stem if self.code else self.path.stem


@dataclass
class Inventory:
    question_papers: list[SourceFile] = field(default_factory=list)
    mark_schemes: dict[str, SourceFile] = field(default_factory=dict)   # pair_key -> file
    notes: list[SourceFile] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def all_files(self) -> list[SourceFile]:
        """Everything the pipeline will open, question papers and notes. Mark schemes are
        opened through the paper they belong to, so they are not listed separately."""
        return [*self.question_papers, *self.notes]

    def papers_without_scheme(self) -> list[SourceFile]:
        """Cambridge-named question papers whose mark scheme was not found."""
        return [q for q in self.question_papers if q.code and q.code.pair_key not in self.mark_schemes]

    def schemes_without_paper(self) -> list[str]:
        """Pair keys of mark schemes with no question paper. Not useless: a compilation can cite them."""
        have = {q.code.pair_key for q in self.question_papers if q.code}
        return sorted(k for k in self.mark_schemes if k not in have)

    def scheme_for(self, paper: SourceFile) -> SourceFile | None:
        return self.mark_schemes.get(paper.code.pair_key) if paper.code else None


def _hidden(parts: tuple[str, ...]) -> bool:
    return any(p.startswith(".") or p in _JUNK_DIRS for p in parts)

def _files(folder: Path) -> list[Path]:
    """Files under a folder at any depth, in a stable order, without hidden files or macOS junk."""
    if not folder.is_dir():
        return []
    return sorted(p for p in folder.rglob("*")
                  if p.is_file() and not _hidden(p.relative_to(folder).parts))

def _show(path: Path, base: Path) -> str:
    try:
        return str(path.relative_to(base))
    except ValueError:
        return path.name

def _classify(inv: Inventory, path: Path, folder_subject: Subject | None, synthetic: bool, base: Path) -> None:
    """Sort one PDF into the inventory, or warn and skip it."""
    name = _show(path, base)
    code = parse_code(path.stem)
    if code is None:
        # No recognisable code. In data/raw/ that is a compilation, which is usable as a question
        # paper; under data/synthetic/ it is a file the generator did not write, so it is skipped.
        if synthetic:
            inv.warnings.append(f"{name}: not a generated-paper name, skipped")
            return
        if _LOOKS_LIKE_MS.search(path.stem):
            inv.warnings.append(f"{name}: looks like a mark scheme but is not named like one "
                                "(9700_s22_ms_22.pdf), skipped")
            return
        if folder_subject is None:
            inv.warnings.append(f"{name}: no syllabus code in the name and no subject folder, skipped")
            return
        _add_paper(inv, SourceFile(path, DocKind.QUESTION_PAPER, folder_subject, None, None, synthetic), base)
        return

    subject = code.subject
    if subject is None:
        inv.warnings.append(f"{name}: syllabus {code.syllabus} is not supported (9700, 9701, 9702), skipped")
        return
    if folder_subject is not None and subject is not folder_subject:
        inv.warnings.append(f"{name}: the code says {subject.value} but it is in {folder_subject.value}/, "
                            f"treated as {subject.value}")
    if code.paper_type is None:
        inv.warnings.append(f"{name}: component {code.component} is not an AS Paper 1 or 2 "
                            "(practical or A2), skipped")
        return

    sf = SourceFile(path, code.kind, subject, code.paper_type, code, synthetic)
    if code.kind is DocKind.MARK_SCHEME:
        other = inv.mark_schemes.get(code.pair_key)
        if other:
            inv.warnings.append(f"{name}: duplicate of {_show(other.path, base)}, skipped")
        else:
            inv.mark_schemes[code.pair_key] = sf
    else:
        _add_paper(inv, sf, base)

def _add_paper(inv: Inventory, sf: SourceFile, base: Path) -> None:
    other = next((q for q in inv.question_papers if q.doc_id == sf.doc_id), None)
    if other:
        inv.warnings.append(f"{_show(sf.path, base)}: same name as {_show(other.path, base)}, skipped")
    else:
        inv.question_papers.append(sf)

def _note(inv: Inventory, path: Path, subject: Subject, base: Path) -> None:
    """Notes carry no code: the folder decides the subject and the file name is the id."""
    sf = SourceFile(path, DocKind.NOTES, subject, None, None)
    other = next((n for n in inv.notes if n.doc_id == sf.doc_id), None)
    if other:
        inv.warnings.append(f"{_show(path, base)}: same name as {_show(other.path, base)}, skipped")
    else:
        inv.notes.append(sf)

def _not_pdf(inv: Inventory, path: Path, base: Path) -> None:
    """A .docx is the one worth naming: the spec says notes are PDF only, and no converter is built."""
    if path.suffix.lower() in (".docx", ".doc"):
        inv.warnings.append(f"{_show(path, base)}: Word documents are not read, "
                            "export it to PDF first. Skipped")
    else:
        inv.warnings.append(f"{_show(path, base)}: not a PDF, skipped")

def _stray(folder: Path, base: Path, inv: Inventory) -> None:
    """Warn about anything in a data folder that is not inside one of the subject folders."""
    if not folder.is_dir():
        return
    subjects = {s.value for s in Subject}
    for item in sorted(folder.iterdir()):
        if item.name.startswith(".") or item.name in _JUNK_DIRS:
            continue
        where = _show(folder, base)
        if item.is_file():
            inv.warnings.append(f"{_show(item, base)}: directly in {where}/, not read. "
                                f"Move it into {where}/<subject>/")
        elif item.name not in subjects:
            inv.warnings.append(f"{where}/{item.name}/: not a subject folder "
                                f"({', '.join(sorted(subjects))}), not read")

def _synthetic_sets(root: Path) -> list[Path]:
    """Each generated set is a folder with a pdfs/ inside it (doubt_bank/, full_papers/).
    A set whose name starts with a dot is the documented way to keep one of two sets out."""
    if not root.is_dir():
        return []
    return sorted(d / "pdfs" for d in root.iterdir()
                  if d.is_dir() and not d.name.startswith(".") and (d / "pdfs").is_dir())

def discover(s: Settings) -> Inventory:
    inv = Inventory()
    base = s.data_dir

    for subject in Subject:
        for path in _files(s.subject_raw_dir(subject.value)):
            if path.suffix.lower() != ".pdf":
                _not_pdf(inv, path, base)
            else:
                _classify(inv, path, subject, synthetic=False, base=base)
    _stray(s.raw_dir, base, inv)

    for subject in Subject:
        for path in _files(s.notes_dir / subject.value):
            if path.suffix.lower() != ".pdf":
                _not_pdf(inv, path, base)
            else:
                _note(inv, path, subject, base)
    _stray(s.notes_dir, base, inv)

    if s.include_synthetic:
        for pdfs in _synthetic_sets(s.synthetic_dir):
            for path in _files(pdfs):
                if path.suffix.lower() != ".pdf":
                    _not_pdf(inv, path, base)
                else:
                    # The generated names carry their own syllabus code, so no folder subject.
                    _classify(inv, path, None, synthetic=True, base=base)

    inv.question_papers.sort(key=lambda f: (f.synthetic, f.subject.value, f.doc_id))
    inv.mark_schemes = dict(sorted(inv.mark_schemes.items()))
    inv.notes.sort(key=lambda f: (f.subject.value, f.path.name))
    return inv
