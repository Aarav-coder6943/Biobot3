"""discover.py: which files are found, how they are sorted, and what is skipped with a warning."""
from __future__ import annotations

from pathlib import Path

import pytest

from biobot.ingest.discover import discover
from biobot.models import DocKind, PaperType, Subject
from helpers import touch

def put(settings, *names: str) -> None:
    """Create empty PDFs at paths relative to the data folder. discover() never opens a
    file, so empty is enough."""
    touch(*(settings.data_dir / name for name in names))

def warnings_about(inventory, text: str) -> list[str]:
    return [w for w in inventory.warnings if text in w]

# ------------------------------------------------------------------- the happy path

def test_a_paper_and_its_scheme_are_paired_without_opening_either(make_settings):
    settings = make_settings()
    put(settings, "raw/biology/9700_s22_qp_22.pdf", "raw/biology/9700_s22_ms_22.pdf")
    inventory = discover(settings)

    assert [q.doc_id for q in inventory.question_papers] == ["9700_s22_qp_22"]
    assert set(inventory.mark_schemes) == {"9700_s22_22"}
    assert inventory.papers_without_scheme() == []
    assert inventory.schemes_without_paper() == []
    assert inventory.warnings == []

    paper = inventory.question_papers[0]
    assert paper.subject is Subject.BIOLOGY
    assert paper.paper_type is PaperType.WRITTEN
    assert paper.kind is DocKind.QUESTION_PAPER
    assert inventory.scheme_for(paper).doc_id == "9700_s22_ms_22"

def test_papers_are_found_in_subfolders(make_settings):
    settings = make_settings()
    put(settings, "raw/chemistry/2022/june/9701_s22_qp_21.pdf")
    inventory = discover(settings)
    assert [q.doc_id for q in inventory.question_papers] == ["9701_s22_qp_21"]

def test_a_paper_with_no_scheme_is_reported_not_dropped(make_settings):
    settings = make_settings()
    put(settings, "raw/physics/9702_w21_qp_22.pdf")
    inventory = discover(settings)
    assert len(inventory.question_papers) == 1
    assert [p.doc_id for p in inventory.papers_without_scheme()] == ["9702_w21_qp_22"]

def test_a_scheme_with_no_paper_is_kept_because_a_compilation_can_cite_it(make_settings):
    settings = make_settings()
    put(settings, "raw/biology/9700_s17_ms_22.pdf")
    inventory = discover(settings)
    assert inventory.schemes_without_paper() == ["9700_s17_22"]

def test_a_compilation_is_taken_as_a_question_paper(make_settings):
    settings = make_settings()
    put(settings, "raw/biology/Unit 2 Biological molecules Paper 2.pdf")
    inventory = discover(settings)
    paper = inventory.question_papers[0]
    assert paper.code is None and paper.paper_type is None
    assert paper.subject is Subject.BIOLOGY          # from the folder it is in
    assert paper.doc_id == "Unit 2 Biological molecules Paper 2"

# ------------------------------------------------------------- what is skipped, and why

def test_a_practical_paper_is_skipped_with_a_reason(make_settings):
    settings = make_settings()
    put(settings, "raw/biology/9700_s22_qp_33.pdf")
    inventory = discover(settings)
    assert inventory.question_papers == []
    assert warnings_about(inventory, "not an AS Paper 1 or 2")

def test_another_syllabus_is_skipped_with_a_reason(make_settings):
    settings = make_settings()
    put(settings, "raw/biology/9609_s22_qp_22.pdf")
    inventory = discover(settings)
    assert inventory.question_papers == []
    assert warnings_about(inventory, "9609 is not supported")

def test_a_word_document_names_itself_rather_than_becoming_a_converter_project(make_settings):
    settings = make_settings()
    put(settings, "notes/biology/transport.docx")
    inventory = discover(settings)
    assert inventory.notes == []
    assert warnings_about(inventory, "Word documents are not read")

def test_a_non_pdf_is_skipped(make_settings):
    settings = make_settings()
    put(settings, "raw/biology/9700_s22_qp_22.txt")
    inventory = discover(settings)
    assert inventory.question_papers == []
    assert warnings_about(inventory, "not a PDF")

def test_a_duplicate_scheme_is_skipped_and_named(make_settings):
    settings = make_settings()
    put(settings, "raw/biology/9700_s22_ms_22.pdf", "raw/biology/old/9700_s22_ms_22.pdf")
    inventory = discover(settings)
    assert len(inventory.mark_schemes) == 1
    assert warnings_about(inventory, "duplicate of")

def test_a_scheme_in_the_wrong_subject_folder_is_used_and_flagged(make_settings):
    settings = make_settings()
    put(settings, "raw/biology/9701_s22_ms_21.pdf")
    inventory = discover(settings)
    assert set(inventory.mark_schemes) == {"9701_s22_21"}
    assert inventory.mark_schemes["9701_s22_21"].subject is Subject.CHEMISTRY
    assert warnings_about(inventory, "treated as chemistry")

def test_a_file_loose_in_the_raw_folder_is_reported(make_settings):
    settings = make_settings()
    put(settings, "raw/9700_s22_qp_22.pdf")
    inventory = discover(settings)
    assert inventory.question_papers == []
    assert warnings_about(inventory, "Move it into raw/<subject>/")

def test_a_folder_that_is_not_a_subject_is_reported(make_settings):
    settings = make_settings()
    put(settings, "raw/maths/9709_s22_qp_12.pdf")
    inventory = discover(settings)
    assert warnings_about(inventory, "not a subject folder")

def test_hidden_files_and_macos_junk_are_ignored_silently(make_settings):
    settings = make_settings()
    put(settings, "raw/biology/.DS_Store", "raw/biology/__MACOSX/9700_s22_qp_22.pdf",
        "raw/biology/9700_s22_qp_22.pdf")
    inventory = discover(settings)
    assert len(inventory.question_papers) == 1
    assert inventory.warnings == []

# ----------------------------------------------------------------------- notes

def test_notes_take_their_subject_from_their_folder(make_settings):
    settings = make_settings()
    put(settings, "notes/biology/transport in plants.pdf")
    inventory = discover(settings)
    assert len(inventory.notes) == 1
    note = inventory.notes[0]
    assert note.kind is DocKind.NOTES
    assert note.subject is Subject.BIOLOGY
    assert note.code is None and note.paper_type is None
    assert note.doc_id == "transport in plants"

# ------------------------------------------------------------------- synthetic

def test_generated_papers_stay_out_of_the_index_unless_the_switch_is_on(make_settings):
    settings = make_settings()
    put(settings, "synthetic/doubt_bank/pdfs/9700_dt_mcq_01_qp.pdf",
        "synthetic/doubt_bank/pdfs/9700_dt_mcq_01_ms.pdf")
    assert discover(settings).question_papers == []

    settings = make_settings(INCLUDE_SYNTHETIC="true")
    inventory = discover(settings)
    assert [q.doc_id for q in inventory.question_papers] == ["9700_dt_mcq_01_qp"]
    assert inventory.question_papers[0].synthetic is True
    assert inventory.question_papers[0].paper_type is PaperType.MCQ

def test_a_generated_set_renamed_with_a_dot_is_left_out(make_settings):
    """The documented way to index one of two overlapping sets."""
    settings = make_settings(INCLUDE_SYNTHETIC="true")
    put(settings, "synthetic/.doubt_bank/pdfs/9700_dt_mcq_01_qp.pdf",
        "synthetic/full_papers/pdfs/9700_s98_qp_22.pdf")
    inventory = discover(settings)
    assert [q.doc_id for q in inventory.question_papers] == ["9700_s98_qp_22"]

def test_a_stray_file_in_a_generated_set_is_skipped_with_a_reason(make_settings):
    settings = make_settings(INCLUDE_SYNTHETIC="true")
    put(settings, "synthetic/doubt_bank/pdfs/notes about the bank.pdf")
    inventory = discover(settings)
    assert inventory.question_papers == []
    assert warnings_about(inventory, "not a generated-paper name")

# ------------------------------------------------------------------- ordering

def test_real_papers_come_before_generated_ones_and_both_are_in_a_stable_order(make_settings):
    settings = make_settings(INCLUDE_SYNTHETIC="true")
    put(settings, "raw/physics/9702_s22_qp_21.pdf", "raw/biology/9700_s22_qp_22.pdf",
        "synthetic/doubt_bank/pdfs/9700_dt_mcq_01_qp.pdf")
    inventory = discover(settings)
    assert [q.doc_id for q in inventory.question_papers] == [
        "9700_s22_qp_22", "9702_s22_qp_21", "9700_dt_mcq_01_qp"]

def test_missing_folders_are_not_an_error(make_settings):
    settings = make_settings()
    inventory = discover(settings)
    assert inventory.question_papers == [] and inventory.notes == []
    assert inventory.warnings == []
