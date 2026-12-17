"""The parsers, against the ground truth recorded when the papers were laid out.

This is the test that says whether the pipeline works. "It parsed" is not a result --
v2 parsed 9700_s98_22 and produced fourteen of its seventeen questions. So every part of
every generated paper is compared field by field: the id, the marks, the question text,
the command word, the stem chain it inherits and the pages it spans; and every row of
every mark scheme: the answer lines verbatim, the marks, the guidance and the codes.

A single mismatch anywhere is a failure, because a student reading an answer has no way
to tell which of the parts was the one that came out wrong.
"""
from __future__ import annotations

import json

import pytest

from biobot.ingest.clean import clean
from biobot.ingest.extract import Role, extract
from biobot.ingest.link import link
from biobot.ingest.ms import parse_mark_scheme
from biobot.ingest.segment_mcq import segment_mcq
from biobot.ingest.segment_qp import segment_questions
from biobot.models import DocKind, Paper, PaperType, Subject, parse_code
from conftest import ground_truth_files, needs_synthetic, pdf_for

WRITTEN = ground_truth_files("written")
MCQ = ground_truth_files("mcq")

def _ids(paths):
    return [json.loads(p.read_text(encoding="utf-8"))["paper_id"] for p in paths]

def _parse_qp(truth):
    data = json.loads(truth.read_text(encoding="utf-8"))
    doc = extract(pdf_for(truth, data["question_paper"]["file"]))
    clean(doc)
    return data, doc

# --------------------------------------------------------------- question papers

@needs_synthetic
@pytest.mark.parametrize("truth", WRITTEN, ids=_ids(WRITTEN))
def test_every_part_of_every_written_paper_matches_the_ground_truth(truth):
    data, doc = _parse_qp(truth)
    questions, report = segment_questions(doc)
    got = {p.id: p for q in questions for p in q.parts}
    want = {item["id"]: item
            for q in data["question_paper"]["questions"] for item in q["items"]}

    assert set(got) == set(want), (
        f"parts found but not in the paper: {sorted(set(got) - set(want))}; "
        f"parts in the paper but not found: {sorted(set(want) - set(got))}")
    for part_id, expected in want.items():
        part = got[part_id]
        assert part.text == expected["text"], part_id
        assert part.marks == expected["marks"], part_id
        assert part.command_word == expected["command_word"], part_id
        assert part.stem_chain == expected["stem_chain"], part_id
        assert (part.start_page, part.end_page) == (expected["start_page"],
                                                    expected["end_page"]), part_id
    assert report.warnings == []

@needs_synthetic
@pytest.mark.parametrize("truth", WRITTEN, ids=_ids(WRITTEN))
def test_written_paper_totals_agree_with_the_paper(truth):
    data, doc = _parse_qp(truth)
    questions, _ = segment_questions(doc)
    assert sum(q.total_marks for q in questions) == data["question_paper"]["total_marks"]

@needs_synthetic
@pytest.mark.parametrize("truth", MCQ, ids=_ids(MCQ))
def test_every_mcq_keeps_its_stem_and_all_four_options(truth):
    data, doc = _parse_qp(truth)
    questions, report = segment_mcq(doc)
    got = {q.number: q for q in questions}
    for expected in data["question_paper"]["questions"]:
        question = got.get(expected["number"])
        assert question is not None, f"Q{expected['number']} was not found"
        assert question.stem == expected["stem"]
        assert question.parts[0].options == expected["options"]
        assert question.parts[0].marks == 1
    assert report.warnings == []

# ------------------------------------------------------------------ mark schemes

@needs_synthetic
@pytest.mark.parametrize("truth", WRITTEN, ids=_ids(WRITTEN))
def test_every_mark_scheme_row_is_read_verbatim(truth):
    data = json.loads(truth.read_text(encoding="utf-8"))
    scheme_data = data["mark_scheme"]
    doc = extract(pdf_for(truth, scheme_data["file"]))
    clean(doc)
    scheme = parse_mark_scheme(doc, parse_code(pdf_for(truth, scheme_data["file"]).stem),
                               Subject(data["subject"]), PaperType(data["paper_type"]))

    assert scheme.format.value == scheme_data["format"]
    want = {row["id"]: row for row in scheme_data["rows"]}
    assert set(scheme.rows) == set(want)
    for row_id, expected in want.items():
        row = scheme.rows[row_id]
        assert row.answer_lines == expected["answer_lines"], row_id
        assert row.marks == expected["marks"], row_id
        assert row.guidance == (expected.get("guidance_lines") or []), row_id
        assert row.codes == (expected.get("mark_codes") or []), row_id
    assert scheme.total_marks == scheme_data["total_marks"]

@needs_synthetic
@pytest.mark.parametrize("truth", MCQ, ids=_ids(MCQ))
def test_every_mcq_key_is_read(truth):
    data = json.loads(truth.read_text(encoding="utf-8"))
    scheme_data = data["mark_scheme"]
    doc = extract(pdf_for(truth, scheme_data["file"]))
    clean(doc)
    scheme = parse_mark_scheme(doc, None, Subject(data["subject"]), PaperType.MCQ)
    want = {str(k): v for k, v in scheme_data["keys"].items()}
    assert {k: row.key for k, row in scheme.rows.items()} == want

# ------------------------------------------------------------------------ link

@needs_synthetic
@pytest.mark.parametrize("truth", WRITTEN[:6], ids=_ids(WRITTEN[:6]))
def test_linking_a_paper_to_its_scheme_leaves_nothing_unmatched(truth):
    data, doc = _parse_qp(truth)
    questions, _ = segment_questions(doc)
    paper = Paper(source=data["question_paper"]["file"], kind=DocKind.QUESTION_PAPER,
                  code=parse_code(data["paper_id"]), page_count=doc.page_count,
                  questions=questions, subject=Subject(data["subject"]),
                  paper_type=PaperType.WRITTEN)

    ms_doc = extract(pdf_for(truth, data["mark_scheme"]["file"]))
    clean(ms_doc)
    scheme = parse_mark_scheme(ms_doc, None, Subject(data["subject"]), PaperType.WRITTEN)

    report = link(paper, scheme)
    assert report.missing == []
    assert report.unused == []
    assert report.mismatched == []
    assert report.linked == len(paper.parts())
    for part in paper.parts():
        assert part.mark_points or part.ms_text, f"{part.id} was linked but carries nothing"

@needs_synthetic
@pytest.mark.parametrize("truth", MCQ[:3], ids=_ids(MCQ[:3]))
def test_linking_an_mcq_writes_the_key_onto_the_part(truth):
    data, doc = _parse_qp(truth)
    questions, _ = segment_mcq(doc)
    paper = Paper(source=data["question_paper"]["file"], kind=DocKind.QUESTION_PAPER,
                  code=None, page_count=doc.page_count, questions=questions,
                  subject=Subject(data["subject"]), paper_type=PaperType.MCQ)
    ms_doc = extract(pdf_for(truth, data["mark_scheme"]["file"]))
    clean(ms_doc)
    scheme = parse_mark_scheme(ms_doc, None, Subject(data["subject"]), PaperType.MCQ)

    report = link(paper, scheme)
    assert report.missing == []
    want = {str(k): v for k, v in data["mark_scheme"]["keys"].items()}
    for part in paper.parts():
        assert part.key == want[part.id], part.id
        assert part.key in part.options

# ---------------------------------------------------------------- clean's rules

@needs_synthetic
def test_a_mark_tag_at_the_top_of_a_page_survives_the_running_header_test():
    """The v2 bug this exists for: an answer line's '[3]' lands at the top of a page as
    often as a header does, and dropping it loses the whole part. Three of the seventeen
    questions in 9700_s98_22 disappeared that way."""
    truth = next(p for p in WRITTEN if "9700_s98_22" in p.name)
    data, doc = _parse_qp(truth)
    questions, _ = segment_questions(doc)
    assert len(questions) == len(data["question_paper"]["questions"]) == 17

@needs_synthetic
def test_question_numbers_and_option_letters_are_never_read_as_page_numbers():
    """Both sit where printing sits -- the top and the bottom of the page -- and both are
    content. The body-column rule is what tells them apart."""
    truth = next(p for p in MCQ if "9702_s98_12" in p.name)
    data, doc = _parse_qp(truth)
    questions, report = segment_mcq(doc)
    assert report.warnings == []
    assert len(questions) == len(data["question_paper"]["questions"]) == 40
    for question in questions:
        assert sorted(question.parts[0].options) == ["A", "B", "C", "D"], question.number

@needs_synthetic
def test_pages_are_emptied_but_never_dropped():
    """Page numbers have to keep matching the PDF, or a citation sends the student to the
    wrong page of the real paper."""
    truth = WRITTEN[0]
    data, doc = _parse_qp(truth)
    assert len(doc.pages) == data["question_paper"]["page_count"]
    assert [p.number for p in doc.pages] == list(range(1, doc.page_count + 1))

@needs_synthetic
def test_a_figure_label_is_kept_but_stays_out_of_the_question_text():
    """'0.6 kg' printed on a trolley is content and is not part of the stem."""
    truth = next(p for p in WRITTEN if "9702_dt_written_01" in p.name)
    data, doc = _parse_qp(truth)
    labels = [l.text for p in doc.pages for l in p.lines if l.role is Role.FIGURE_LABEL]
    assert "0.6 kg" in labels and "string" in labels
    questions, _ = segment_questions(doc)
    stem = next(q.stem for q in questions if q.number == 2)
    assert "0.6 kg" not in stem
    assert stem.startswith("Fig. 2.1 shows a trolley")

@needs_synthetic
def test_superscripts_survive_normalisation():
    """'Mn2+' and 'Mn(2+)' are different things, and the mark scheme wants the one the
    paper printed."""
    truth = next(p for p in WRITTEN if "9701_dt_written_01" in p.name)
    data, doc = _parse_qp(truth)
    questions, _ = segment_questions(doc)
    text = " ".join(p.text for q in questions for p in q.parts)
    assert "⁺" in text, "a superscript plus was folded onto the line"
