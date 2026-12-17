"""Run the stages, in this order, once per file.

    discover -> extract -> clean -> segment -> mark scheme -> link -> figures -> chunk

The failure policy is the point of this module, and it is not negotiable:

One bad PDF never stops the run, and never costs that paper the chunks it already has.
A file that throws is reported and skipped, and because it was marked as seen before the
attempt, the sweep at the end does not then mistake it for a PDF someone deleted and
remove its chunks. A paper that is genuinely gone does lose them.

Everything here is warnings and errors accumulated into a report. Nothing is swallowed:
a warning is a result, and a pipeline that quietly produced three questions from a
seventeen-question paper has failed whether or not it raised.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from ..config import Settings
from ..index.chunker import chunk_notes, chunk_paper
from ..models import Chunk, DocKind, MarkScheme, Paper, PaperType
from . import figures as figures_stage
from .clean import clean
from .discover import Inventory, SourceFile, discover
from .extract import ExtractError, extract
from .link import LinkReport, link
from .ms import parse_mark_scheme
from .segment_mcq import segment_mcq
from .segment_notes import segment_notes
from .segment_qp import attach_tables, segment_questions

@dataclass
class FileResult:
    doc_id: str
    source: str
    chunks: list[Chunk] = field(default_factory=list)
    paper: Paper | None = None
    questions: int = 0
    parts: int = 0
    warnings: list[str] = field(default_factory=list)
    error: str | None = None

    @property
    def ok(self) -> bool:
        return self.error is None

@dataclass
class IngestReport:
    files: list[FileResult] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)      # from discover, and run-wide
    removed: list[str] = field(default_factory=list)       # papers whose PDF is gone

    @property
    def failed(self) -> list[FileResult]:
        return [f for f in self.files if not f.ok]

    @property
    def chunks(self) -> int:
        return sum(len(f.chunks) for f in self.files)

    def summary(self) -> str:
        ok = len(self.files) - len(self.failed)
        parts = sum(f.parts for f in self.files)
        return (f"{ok} file(s) read, {len(self.failed)} failed, "
                f"{parts} answerable part(s), {self.chunks} chunk(s)")

def _parse_paper(source: SourceFile, settings: Settings,
                 inventory: Inventory, result: FileResult) -> Paper | None:
    doc = extract(source.path)
    report = clean(doc)
    result.warnings.extend(doc.warnings)
    result.warnings.extend(report.warnings)

    if source.paper_type is PaperType.MCQ:
        questions, seg = segment_mcq(doc)
    else:
        questions, seg = segment_questions(doc)
        attach_tables(questions, doc.pages)
    result.warnings.extend(seg.warnings)

    paper = Paper(source=source.path.name, kind=DocKind.QUESTION_PAPER, code=source.code,
                  page_count=doc.page_count, questions=questions, subject=source.subject,
                  paper_type=source.paper_type, synthetic=source.synthetic)

    scheme = _parse_scheme(source, inventory, result)
    link_report = link(paper, scheme)
    _report_link(link_report, source, scheme, result)

    figure_report = figures_stage.crop_figures(paper, doc, settings.figures_dir)
    result.warnings.extend(figure_report.warnings)

    result.questions = len(questions)
    result.parts = len(paper.parts())
    return paper

def _parse_scheme(source: SourceFile, inventory: Inventory,
                  result: FileResult) -> MarkScheme | None:
    ms_file = inventory.scheme_for(source)
    if ms_file is None:
        if source.code is not None:
            result.warnings.append(
                f"{source.path.name}: no mark scheme was found for it, so its questions "
                "carry no examiner wording. Add the matching _ms_ PDF and ingest again")
        return None
    try:
        ms_doc = extract(ms_file.path)
        clean(ms_doc)
        scheme = parse_mark_scheme(ms_doc, ms_file.code, ms_file.subject, ms_file.paper_type)
    except ExtractError as e:
        # A broken mark scheme costs the examiner wording, not the questions.
        result.warnings.append(f"{ms_file.path.name}: {e}. The questions were kept without it")
        return None
    result.warnings.extend(scheme.warnings)
    return scheme

def _report_link(report: LinkReport, source: SourceFile, scheme: MarkScheme | None,
                 result: FileResult) -> None:
    if scheme is None:
        return
    if report.missing:
        result.warnings.append(
            f"{source.path.name}: {len(report.missing)} part(s) have no mark-scheme row "
            f"({', '.join(report.missing[:6])}{'...' if len(report.missing) > 6 else ''})")
    if report.unused:
        result.warnings.append(
            f"{scheme.source}: {len(report.unused)} row(s) matched no question "
            f"({', '.join(report.unused[:6])}{'...' if len(report.unused) > 6 else ''})")
    result.warnings.extend(report.mismatched)
    result.warnings.extend(report.warnings)

def _write_processed(paper: Paper, settings: Settings) -> None:
    """A JSON copy of the tree, so the parse can be inspected without opening Chroma."""
    settings.processed_dir.mkdir(parents=True, exist_ok=True)
    target = settings.processed_dir / f"{paper.paper_id}.json"
    target.write_text(json.dumps(paper.to_dict(), indent=1, ensure_ascii=False), encoding="utf-8")

def ingest_file(source: SourceFile, settings: Settings, inventory: Inventory,
                count=None) -> FileResult:
    """One file, end to end. Never raises: a failure comes back on the result."""
    result = FileResult(doc_id=source.doc_id, source=source.path.name)
    try:
        if source.kind is DocKind.NOTES:
            doc = extract(source.path)
            clean_report = clean(doc)
            result.warnings.extend(doc.warnings + clean_report.warnings)
            sections, notes_report = segment_notes(doc)
            result.warnings.extend(notes_report.warnings)
            result.chunks = chunk_notes(sections, source.doc_id, source.subject, count)
            result.parts = len(sections)
        else:
            paper = _parse_paper(source, settings, inventory, result)
            if paper is not None:
                _write_processed(paper, settings)
                result.paper = paper
                result.chunks = chunk_paper(paper, count)
    except ExtractError as e:
        result.error = str(e)
    except Exception as e:                       # a parser bug must not take the run down
        result.error = f"{source.path.name}: {type(e).__name__} while parsing it ({e})"
    return result

def run(settings: Settings, store=None, embed=None, count=None,
        only: str | None = None) -> IngestReport:
    """Every source file, then the sweep for PDFs that are gone.

    `store` and `embed` are optional so the whole pipeline can be run and checked with no
    model and no vector store at all -- which is how the parsers are tested against the
    synthetic ground truth.
    """
    inventory = discover(settings)
    report = IngestReport(warnings=list(inventory.warnings))
    for source in inventory.all_files:
        if only and only not in source.path.name:
            continue
        result = ingest_file(source, settings, inventory, count)
        report.files.append(result)
        if store is not None and result.ok:
            store.sync_paper(result.doc_id, result.chunks, embed)

    if store is not None and only is None:
        # Everything that was read this run, failures included: a paper whose parser threw
        # keeps the chunks it already had rather than being treated as deleted.
        seen = {f.doc_id for f in report.files}
        for paper_id in sorted(store.paper_ids() - seen):
            if paper_id.startswith("correction:"):
                continue                          # corrections belong to no file on disk
            if store.delete_paper(paper_id):
                report.removed.append(paper_id)
    return report
