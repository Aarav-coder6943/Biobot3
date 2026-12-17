"""The pipeline's failure policy, and the evals' one rule about which papers count."""
from __future__ import annotations

import json
import shutil

import pytest

from biobot.evals.cases import build, from_ground_truth, load_split, split_of
from biobot.evals.report import compare, summarise
from biobot.evals.run import (check_calculation, match_points, predicted_key, score_case)
from biobot.evals.cases import Case
from biobot.ingest import pipeline
from biobot.ingest.discover import discover
from conftest import SYNTHETIC, ground_truth_files, needs_synthetic

@pytest.fixture
def synthetic_settings(make_settings, tmp_path):
    """A data folder holding a copy of one generated set, and nothing else."""
    settings = make_settings(INCLUDE_SYNTHETIC="true")
    target = settings.synthetic_dir / "full_papers"
    target.parent.mkdir(parents=True, exist_ok=True)
    shutil.copytree(SYNTHETIC / "full_papers", target)
    return settings

# --------------------------------------------------------------- the pipeline

@needs_synthetic
def test_the_whole_pipeline_runs_with_no_model_and_no_store(synthetic_settings):
    """Every stage from discover to chunk, with no embedder and no Chroma. That is how
    the parsers are checked against the ground truth, and it is also the proof that
    nothing in ingest quietly needs the LLM."""
    report = pipeline.run(synthetic_settings)
    assert len(report.files) == 9
    assert report.failed == []
    assert report.chunks == sum(f.parts for f in report.files)
    assert all(f.warnings == [] for f in report.files), [
        w for f in report.files for w in f.warnings]

@needs_synthetic
def test_each_paper_is_written_out_as_json_for_inspection(synthetic_settings):
    pipeline.run(synthetic_settings)
    written = sorted(p.stem for p in synthetic_settings.processed_dir.glob("*.json"))
    assert "9700_s98_qp_22" in written
    data = json.loads((synthetic_settings.processed_dir / "9700_s98_qp_22.json").read_text(encoding="utf-8"))
    assert data["subject"] == "biology"
    assert len(data["questions"]) == 17

@needs_synthetic
def test_one_broken_pdf_never_stops_the_run(synthetic_settings):
    broken = synthetic_settings.synthetic_dir / "full_papers" / "pdfs" / "9700_s98_qp_22.pdf"
    broken.write_bytes(b"this is not a PDF at all")
    report = pipeline.run(synthetic_settings)
    assert [f.source for f in report.failed] == ["9700_s98_qp_22.pdf"]
    assert len(report.files) == 9                     # the other eight still ran
    assert report.chunks > 0

@needs_synthetic
def test_a_failed_paper_keeps_the_chunks_it_already_had(synthetic_settings, embedder,
                                                        store):
    """A parser that throws must not be mistaken for a PDF someone deleted."""
    pipeline.run(synthetic_settings, store=store, embed=embedder.embed,
                 count=embedder.count_tokens)
    before = len(store.hashes_for("9700_s98_qp_22"))
    assert before > 0

    broken = synthetic_settings.synthetic_dir / "full_papers" / "pdfs" / "9700_s98_qp_22.pdf"
    broken.write_bytes(b"this is not a PDF at all")
    report = pipeline.run(synthetic_settings, store=store, embed=embedder.embed,
                          count=embedder.count_tokens)
    assert report.failed
    assert len(store.hashes_for("9700_s98_qp_22")) == before
    assert "9700_s98_qp_22" not in report.removed

@needs_synthetic
def test_a_deleted_pdf_does_lose_its_chunks(synthetic_settings, embedder, store):
    pipeline.run(synthetic_settings, store=store, embed=embedder.embed,
                 count=embedder.count_tokens)
    assert store.hashes_for("9700_s98_qp_22")

    (synthetic_settings.synthetic_dir / "full_papers" / "pdfs"
     / "9700_s98_qp_22.pdf").unlink()
    report = pipeline.run(synthetic_settings, store=store, embed=embedder.embed,
                          count=embedder.count_tokens)
    assert "9700_s98_qp_22" in report.removed
    assert store.hashes_for("9700_s98_qp_22") == {}

@needs_synthetic
def test_a_second_run_changes_nothing(synthetic_settings, embedder, store):
    pipeline.run(synthetic_settings, store=store, embed=embedder.embed,
                 count=embedder.count_tokens)
    count = store.count()
    embedded: list[str] = []

    def spy(texts):
        embedded.extend(texts)
        return embedder.embed(texts)

    pipeline.run(synthetic_settings, store=store, embed=spy, count=embedder.count_tokens)
    assert store.count() == count
    assert embedded == [], "an unchanged paper was re-embedded"

@needs_synthetic
def test_corrections_are_not_swept_away_by_a_missing_pdf(synthetic_settings, embedder,
                                                         store, repo):
    from biobot.learn.corrections import publish_correction
    pipeline.run(synthetic_settings, store=store, embed=embedder.embed,
                 count=embedder.count_tokens)
    correction = repo.add_correction("biology", "a question", "the answer",
                                     auto_approve=True)
    chunk_id = publish_correction(correction, store, embedder.embed, repo)

    report = pipeline.run(synthetic_settings, store=store, embed=embedder.embed,
                          count=embedder.count_tokens)
    assert report.removed == []
    assert store.get(chunk_id) is not None

# ----------------------------------------------------------------- the split

def test_a_paper_knows_which_split_it_belongs_to():
    split = load_split()
    assert split_of("9700_dt_mcq_01", split) == "practice"
    assert split_of("9700_dt_mcq_02", split) == "holdout"
    assert split_of("9702_dt_written_03", split) == "practice"
    assert split_of("9702_dt_written_05", split) == "holdout"
    assert split_of("9700_s98_22", split) == "unassigned"

def test_the_two_splits_never_overlap():
    split = load_split()
    for key in ("mcq_sets", "written_sets"):
        assert not set(split["practice"][key]) & set(split["holdout"][key])

@needs_synthetic
def test_cases_are_built_into_separate_files_per_split(tmp_path):
    counts = build(SYNTHETIC / "doubt_bank" / "ground_truth", tmp_path, load_split())
    assert counts["holdout"] > 0 and counts["practice"] > 0
    holdout = [json.loads(line) for line in (tmp_path / "holdout.jsonl").read_text(encoding="utf-8").splitlines()]
    assert {c["split"] for c in holdout} == {"holdout"}
    assert {c["kind"] for c in holdout} <= {"mcq", "written", "calculation"}

@needs_synthetic
def test_an_mcq_case_carries_its_key_and_a_written_case_its_mark_points():
    split = load_split()
    mcq = from_ground_truth(SYNTHETIC / "doubt_bank" / "ground_truth"
                            / "9700_dt_mcq_02.json", split)
    assert mcq and all(c.kind == "mcq" and c.key in "ABCD" for c in mcq)
    written = from_ground_truth(SYNTHETIC / "doubt_bank" / "ground_truth"
                                / "9700_dt_written_05.json", split)
    assert written and any(c.points for c in written)

# ---------------------------------------------------------------- the scoring

@pytest.mark.parametrize("answer, expected", [
    ("Answer: C\nBecause the curve...", "C"),
    ("The key is B.", "B"),
    ("answer = D", "D"),
    ("A\n\nTubulin is the protein.", "A"),
    ("I think it depends on the question.", None),
])
def test_the_key_is_read_from_the_answer_not_from_the_reasoning(answer, expected):
    assert predicted_key(answer) == expected

def test_a_fluent_explanation_with_the_wrong_letter_fails():
    case = Case(id="x", kind="mcq", subject="biology", question="?", paper_id="p",
                part_id="1", split="holdout", key="C")
    result = score_case(case, "Answer: A\nTubulin forms microtubules, which is correct "
                              "about the biology but not the option asked for.", "strong")
    assert result.passed is False
    assert "gave A" in result.detail

def test_a_right_number_with_the_wrong_unit_fails():
    case = Case(id="x", kind="calculation", subject="physics", question="?", paper_id="p",
                part_id="1", split="holdout", value=2.45, unit="m s⁻²")
    passed, detail = check_calculation(case, "The acceleration is 2.45 N.")
    assert passed is False and "unit" in detail
    passed, _ = check_calculation(case, "a = 2.45 m s⁻²")
    assert passed is True

def test_a_number_within_the_rounding_rule_passes():
    case = Case(id="x", kind="calculation", subject="physics", question="?", paper_id="p",
                part_id="1", split="holdout", value=6.7, unit="%")
    assert check_calculation(case, "total = 6.8 %")[0] is True
    assert check_calculation(case, "total = 9.1 %")[0] is False

def test_written_points_are_counted_not_invented():
    case = Case(id="x", kind="written", subject="biology", question="?", paper_id="p",
                part_id="1", split="holdout",
                points=["form the spindle", "attach to the centromeres of the chromosomes"])
    matched, available = match_points(case, "Microtubules form the spindle.")
    assert (matched, available) == (1, 2)
    result = score_case(case, "Microtubules form the spindle.", "strong")
    assert result.passed is False
    assert result.detail == "1/2 mark points found"

# ---------------------------------------------------------------- the report

def test_a_practice_run_is_never_reported_as_a_score():
    report = {"split": "practice", "scored": False, "cases": 10, "passed": 9,
              "seconds": 1, "by_subject": {}, "by_kind": {}, "by_section": {}}
    assert "not a score" in summarise(report)
    assert "not a score" in compare(report, report)

def test_two_runs_with_different_embedding_models_are_not_compared():
    now = {"split": "holdout", "scored": True, "cases": 10, "passed": 9,
           "embed_model": "new", "model": "m"}
    before = {"split": "holdout", "scored": True, "cases": 10, "passed": 4,
              "embed_model": "old", "model": "m"}
    assert "not comparable" in compare(now, before)
    assert "Re-measure" in compare(now, before) or "re-measure" in compare(now, before)

def test_a_move_in_the_held_out_score_is_reported_plainly():
    now = {"split": "holdout", "scored": True, "cases": 10, "passed": 9,
           "embed_model": "e", "model": "m"}
    before = {"split": "holdout", "scored": True, "cases": 10, "passed": 6,
              "embed_model": "e", "model": "m"}
    assert "up 3" in compare(now, before)
