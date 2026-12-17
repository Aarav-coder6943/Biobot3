"""models.py: codes, enums, command words, ids, serialisation, and agreement with the synthetic ground truth."""
import json

import pytest

from biobot import config
from biobot.models import (BankCode, Chunk, ChunkKind, DocKind, FigureKind, FigureRef, MarkRow, MarkPoint,
                           MarkScheme, MsFormat, Paper, PaperCode, PaperType, Part, Question, Subject,
                           detect_command_word, make_part_id, marks_from_codes, parse_code, parse_part_id)

GT_FILES = sorted((config.ROOT / "data" / "synthetic").glob("*/ground_truth/*.json"))

# ------------------------------------------------------------------ enums

def test_subject_values_match_the_raw_folders():
    assert [s.value for s in Subject] == list(config.SUBJECT_DIRS)

def test_syllabus_codes_and_subjects():
    assert Subject.from_syllabus("9701") is Subject.CHEMISTRY
    assert Subject.from_syllabus("9709") is None
    assert Subject.PHYSICS.syllabus == "9702"

@pytest.mark.parametrize("component, expected", [
    ("11", PaperType.MCQ), ("12", PaperType.MCQ), ("13", PaperType.MCQ),
    ("21", PaperType.WRITTEN), ("22", PaperType.WRITTEN), ("23", PaperType.WRITTEN),
    ("31", None), ("33", None), ("41", None), ("5", None), ("", None),
])    
def test_component_decides_the_paper_type(component, expected):
    assert PaperType.from_component(component) is expected

# ------------------------------------------------------------------ codes

def test_paper_code_round_trip_and_pairing():
    qp, ms = PaperCode.parse("9700_s22_qp_22"), PaperCode.parse("9700_S22_MS_22")
    assert qp.kind is DocKind.QUESTION_PAPER and ms.kind is DocKind.MARK_SCHEME
    assert qp.pair_key == ms.pair_key == "9700_s22_22"
    assert qp.stem == "9700_s22_qp_22" and ms.stem == "9700_s22_ms_22"
    assert qp.label == "9700/22/M/J/22" and PaperCode.parse("9701_w25_qp_12").label == "9701/12/O/N/25"

@pytest.mark.parametrize("stem", ["9700_s22_qp", "9700_x22_qp_22", "notes_cells", "9700_s22_qp_222", ""])
def test_not_a_paper_code(stem):
    assert PaperCode.parse(stem) is None

def test_code_gives_subject_and_type_or_none():
    c = PaperCode.parse("9702_s99_qp_12")
    assert (c.subject, c.paper_type) == (Subject.PHYSICS, PaperType.MCQ)
    assert PaperCode.parse("9709_s22_qp_12").subject is None            # a syllabus we do not handle
    assert PaperCode.parse("9702_s26_qp_33").paper_type is None         # practical paper: not handled

def test_bank_code_and_dispatch():
    qp, ms = BankCode.parse("9702_dt_mcq_01_qp"), parse_code("9702_dt_mcq_01_ms")
    assert isinstance(ms, BankCode) and qp.pair_key == ms.pair_key == "9702_dt_mcq_01"
    assert (qp.subject, qp.paper_type, qp.set_no) == (Subject.PHYSICS, PaperType.MCQ, 1)
    assert qp.stem == "9702_dt_mcq_01_qp" and "mcq set 01" in qp.label
    assert isinstance(parse_code("9700_s22_qp_22"), PaperCode)
    assert parse_code("9700_dt_oral_01_qp") is None and parse_code("random") is None

# ---------------------------------------------------------- command words

@pytest.mark.parametrize("text, expected", [
    ("Explain why the rate falls.", "Explain"),
    ("Write the equation for the reaction.", "Write"),
    ("Deduce the molecular formula.", "Deduce"),
    ("Estimate the kinetic energy of the car.", "Estimate"),
    ("In the space below, draw a graph.", "Draw"),
    ("Fig. 1.1 shows a graph. On Fig. 1.1, sketch the variation of v with t.", "Sketch"),
    ("... Fig. 2.2 With reference to Fig. 2.2, state the pH.", "State"),
    ("Nothing in here is a request.", None),
])
def test_command_words(text, expected):
    assert detect_command_word(text) == expected

# ------------------------------------------------------- part ids, mark codes

@pytest.mark.parametrize("pid, parsed", [("3(b)(ii)", (3, ("b", "ii"))), ("12(a)", (12, ("a",))), ("7", (7, ()))])
def test_part_ids_round_trip(pid, parsed):
    assert parse_part_id(pid) == parsed and make_part_id(*parsed) == pid

@pytest.mark.parametrize("bad", ["", "(a)", "3(B)", "3 b", "Q3"])
def test_bad_part_ids(bad):
    with pytest.raises(ValueError):
        parse_part_id(bad)

def test_marks_from_codes():
    assert marks_from_codes(["C1", "A1"]) == 2
    assert marks_from_codes(["B2", "M1"]) == 3 and marks_from_codes([]) == 0
    for bad in ("X1", "C", "C10", "c1"):
        with pytest.raises(ValueError):
            marks_from_codes([bad])

# ----------------------------------------------------------------- dataclasses

def _part(**kw):
    base = dict(id="1(a)", label_path=["a"], text="State x.", marks=1, command_word="State",
                stem_chain=["stem"], start_page=2, end_page=2)
    return Part(**{**base, **kw})

def test_part_refuses_nonsense():
    with pytest.raises(ValueError, match="marks"):
         _part(marks=-1)
    with pytest.raises(ValueError, match="key"):
        _part(options={"A": "a", "B": "b"}, key="E")
    assert _part(options={"A": "a", "B": "b"}, key="B").key == "B"

def _written_paper():
    part = _part(mark_points=[MarkPoint("peptide bond", ["peptide link"], ["I covalent"])], ms_text="peptide (bond) ;",
                 ms_codes=["C1", "A1"], ms_guidance="allow ecf")
    q = Question(1, "Proteins.", [part], 2, 2, ref=None, section="2",
                 figures=[FigureRef("Fig. 1.1", 2, FigureKind.RASTER, [10.0, 20.0, 200.0, 180.0], "9700_x_q1.png")])
    return Paper("9700_s99_qp_22.pdf", DocKind.QUESTION_PAPER, PaperCode.parse("9700_s99_qp_22"), 4, [q], synthetic=True)

def _mcq_paper():
    part = _part(id="7", label_path=[], text="Which quantity is a vector?", marks=1, command_word=None,
                 options={"A": "mass", "B": "speed", "C": "displacement", "D": "energy"}, key="C")
    q = Question(7, "Which quantity is a vector?", [part], 3, 3)
    return Paper("9702_dt_mcq_01_qp.pdf", DocKind.QUESTION_PAPER, BankCode.parse("9702_dt_mcq_01_qp"), 6, [q], synthetic=True)

@pytest.mark.parametrize("make", [_written_paper, _mcq_paper])
def test_paper_survives_json(make):
    paper = make()
    again = Paper.from_dict(json.loads(json.dumps(paper.to_dict())))
    assert again == paper

def test_paper_takes_subject_and_type_from_its_code_or_its_folder():
    w, m = _written_paper(), _mcq_paper()
    assert (w.subject, w.paper_type, w.label) == (Subject.BIOLOGY, PaperType.WRITTEN, "9700/22/M/J/99")
    assert (m.subject, m.paper_type) == (Subject.PHYSICS, PaperType.MCQ)
    notes = Paper("compilation.pdf", DocKind.QUESTION_PAPER, None, 10, [], subject=Subject.CHEMISTRY)
    assert (notes.subject, notes.paper_id, notes.label) == (Subject.CHEMISTRY, "compilation", "compilation")
    assert Paper.from_dict(notes.to_dict()) == notes

def test_totals_and_part_listing():
    p = _written_paper()
    assert p.questions[0].total_marks == 1 and [x.id for x in p.parts()] == ["1(a)"]
    ms = MarkScheme("x.pdf", p.code, MsFormat.PHYS, 2,
                    {"1(a)": MarkRow("1(a)", 2, codes=["C1", "A1"]), "1(b)": MarkRow("1(b)", 1, codes=["B1"])})
    assert ms.total_marks == 3 and ms.pair_key == "9700_s99_22"

def test_chunk_metadata_is_cleaned_for_chroma():
    raw = {"subject": Subject.PHYSICS, "kind": ChunkKind.QUESTION_PAPER, "marks": 2, "synthetic": False,
           "gap": None, "tags": ["a", "b"], "bbox": (1, 2)}
    assert Chunk.clean_metadata(raw) == {"subject": "physics", "kind": "qp", "marks": 2, "synthetic": False,
                                         "tags": "a | b", "bbox": "1 | 2"}

@pytest.mark.skipif(not GT_FILES, reason="synthetic ground truth not in data/synthetic yet (step 2)")
@pytest.mark.parametrize("path", GT_FILES, ids=lambda p: f"{p.parent.parent.name}/{p.stem}")
def test_enums_and_codes_agree_with_ground_truth(path):
    gt = json.loads(path.read_text(encoding="utf-8"))
    assert Subject(gt["subject"]).syllabus == gt["syllabus"]
    assert PaperType(gt["paper_type"])
    assert MsFormat(gt["mark_scheme"]["format"])
    for q in gt["question_paper"]["questions"]:
        if q["figure"]:
            assert FigureKind(q["figure"]["kind"])
    code = parse_code(gt["question_paper"]["file"].removesuffix(".pdf"))
    assert code is not None and code.pair_key == parse_code(gt["mark_scheme"]["file"].removesuffix(".pdf")).pair_key
    assert code.subject is Subject(gt["subject"]) and code.paper_type is PaperType(gt["paper_type"])


@pytest.mark.skipif(not GT_FILES, reason="synthetic ground truth not in data/synthetic yet (step 2)")
def test_command_word_detector_reproduces_every_written_ground_truth_item():
    wrong, total = [], 0
    for path in GT_FILES:
        gt = json.loads(path.read_text(encoding="utf-8"))
        for q in gt["question_paper"]["questions"]:
            for item in q.get("items", []):
                total += 1
                if detect_command_word(item["text"]) != item["command_word"]:
                    wrong.append((gt["paper_id"], item["id"], item["command_word"], detect_command_word(item["text"])))
    assert total > 250 and not wrong, wrong[:10]

    