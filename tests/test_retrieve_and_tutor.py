"""The corrective gate, the token budget, the calculator and the tutor's one path.

These are the invariants that make this corrective RAG rather than retrieve-and-hope:
the subject is a filter, the grade is decided before generation, "not covered" sends no
chunks at all, and an approved correction outranks a paper.
"""
from __future__ import annotations

import pytest

from biobot.index.chunker import content_hash
from biobot.index.store import Hit
from biobot.models import Chunk, ChunkKind, Coverage, Subject
from biobot.retrieve.retriever import Retriever, grade, mmr
from biobot.tutor import calc
from biobot.tutor.agent import Tutor, compute, is_follow_up, search_query
from biobot.tutor.context import Turn, approx_tokens, fit
from biobot.tutor.prompts import build_system_prompt

def chunk(cid: str, text: str, subject: str = "biology", kind=ChunkKind.QUESTION_PAPER,
          paper_id: str | None = None, question: int = 1) -> Chunk:
    meta = Chunk.clean_metadata({"paper_id": paper_id or cid.split(":")[0],
                                 "subject": subject, "kind": kind, "citation": cid,
                                 "question": question})
    meta["content_hash"] = content_hash(text, meta)
    return Chunk(id=cid, text=text, search_text=text, metadata=meta)

@pytest.fixture
def filled(store, embedder):
    store.sync_paper("bio", [
        chunk("bio:1", "explain how water moves through the xylem in a plant", question=1),
        chunk("bio:2", "explain how water moves through the xylem by transpiration pull",
              question=1),
        chunk("bio:3", "describe the structure of a chloroplast and its membranes",
              question=2),
        chunk("bio:4", "state the function of the ribosome in protein synthesis",
              question=3),
    ], embedder.embed)
    store.sync_paper("chem", [
        chunk("chem:1", "explain how water moves through the xylem in a plant",
              subject="chemistry", question=1)], embedder.embed)
    return store

# ----------------------------------------------------------------- the grade

def test_the_bands_come_from_settings_not_from_a_number_in_the_code(make_settings):
    settings = make_settings(BIOBOT_SIM_STRONG="0.80", BIOBOT_SIM_WEAK="0.60")
    assert grade(0.81, settings) is Coverage.STRONG
    assert grade(0.80, settings) is Coverage.STRONG
    assert grade(0.79, settings) is Coverage.WEAK
    assert grade(0.60, settings) is Coverage.WEAK
    assert grade(0.59, settings) is Coverage.NONE

def test_a_question_the_papers_do_not_cover_sends_no_chunks_at_all(filled, embedder,
                                                                   make_settings):
    """An unrelated past paper in the prompt is an invitation to treat it as evidence."""
    settings = make_settings()
    retriever = Retriever(filled, embedder, settings)
    out = retriever.retrieve("how do I bake sourdough bread with a starter", Subject.BIOLOGY)
    assert out.coverage is Coverage.NONE
    assert out.hits == []
    assert out.citations == []

def test_retrieval_never_crosses_into_another_subject(filled, embedder, make_settings):
    settings = make_settings()
    retriever = Retriever(filled, embedder, settings)
    out = retriever.retrieve("explain how water moves through the xylem in a plant",
                             Subject.CHEMISTRY)
    assert [h.id for h in out.hits] == ["chem:1"]
    assert all(h.metadata["subject"] == "chemistry" for h in out.hits)

def test_an_embedding_model_that_does_not_match_the_store_is_an_error(filled, embedder,
                                                                      make_settings):
    class Other:
        model_name = "something-else"
        def embed_query(self, text): return [0.0]
    with pytest.raises(RuntimeError) as error:
        Retriever(filled, Other(), make_settings()).retrieve("x", Subject.BIOLOGY)
    assert "ingest --reset" in str(error.value)

def test_an_approved_correction_is_retrieved_first(filled, embedder, make_settings):
    settings = make_settings()
    filled.add_chunks([chunk("correction:1",
                             "explain how water moves through the xylem in a plant",
                             kind=ChunkKind.CORRECTION, paper_id="correction:1")],
                      embedder.embed)
    out = Retriever(filled, embedder, settings).retrieve(
        "explain how water moves through the xylem in a plant", Subject.BIOLOGY)
    assert out.hits[0].id == "correction:1"
    assert out.used_correction is True

def test_a_correction_that_does_not_match_is_not_used(filled, embedder, make_settings):
    """'A correction is used only when the retriever actually returned it.' Ranking them
    first does not mean smuggling an unrelated one past the floor."""
    filled.add_chunks([chunk("correction:9", "zymase catalyses glycolysis in yeast",
                             kind=ChunkKind.CORRECTION, paper_id="correction:9")],
                      embedder.embed)
    settings = make_settings(BIOBOT_SIM_STRONG="0.70", BIOBOT_SIM_WEAK="0.60")
    out = Retriever(filled, embedder, settings).retrieve(
        "explain how water moves through the xylem in a plant", Subject.BIOLOGY)
    assert out.hits, "the question itself should still be covered"
    assert "correction:9" not in [h.id for h in out.hits]
    assert out.used_correction is False

# -------------------------------------------------------------------- mmr

def test_mmr_prefers_a_different_question_to_a_near_duplicate():
    """Sibling parts share one long stem and embed almost identically, so plain top-k
    spends three of its four slots on one question."""
    a = Hit("a", "", {}, 0.90, [1.0, 0.0])
    near = Hit("a2", "", {}, 0.89, [0.999, 0.044])
    other = Hit("b", "", {}, 0.70, [0.0, 1.0])
    picked = mmr([1.0, 0.0], [a, near, other], k=2, lambda_=0.7)
    assert [h.id for h in picked] == ["a", "b"]

def test_at_lambda_one_mmr_is_plain_top_k():
    a = Hit("a", "", {}, 0.90, [1.0, 0.0])
    near = Hit("a2", "", {}, 0.89, [0.999, 0.044])
    other = Hit("b", "", {}, 0.70, [0.0, 1.0])
    picked = mmr([1.0, 0.0], [a, near, other], k=2, lambda_=1.0)
    assert [h.id for h in picked] == ["a", "a2"]

# --------------------------------------------------------------- the prompt

def flat(text: str) -> str:
    """Prompts are wrapped Markdown, so assertions match on the words, not the line breaks."""
    return " ".join(text.lower().split())

def test_the_prompt_for_an_uncovered_question_tells_the_model_to_refuse():
    prompt = flat(build_system_prompt(Subject.BIOLOGY, Coverage.NONE, hits=[]))
    assert "no match" in prompt
    assert "do not cover this question" in prompt
    assert "do not invent a citation" in prompt

def test_no_prompt_file_tells_the_model_to_answer_anyway():
    """A prompt cannot relax the grade. This is the sentence that would undo the loop."""
    for coverage in Coverage:
        lowered = flat(build_system_prompt(Subject.PHYSICS, coverage, hits=[]))
        assert "best mark-scheme style answer" not in lowered
        assert "if you are unsure, write" not in lowered
        assert "never invent mark-scheme wording" in lowered

def test_the_mcq_rules_are_added_only_for_a_multiple_choice_hit():
    plain = build_system_prompt(Subject.BIOLOGY, Coverage.STRONG, hits=[], is_mcq=False)
    mcq = build_system_prompt(Subject.BIOLOGY, Coverage.STRONG, hits=[], is_mcq=True)
    assert "Answer: C" not in plain
    assert "Answer: C" in mcq and "wrong letter is a failed answer" in mcq

# --------------------------------------------------------------- the budget

def test_the_system_prompt_and_the_question_are_never_cut():
    system = "SYSTEM " * 40
    question = "QUESTION " * 10
    budget = fit(system, ["source " * 200], question, [], num_ctx=400, answer_tokens=100)
    assert budget.system.startswith("SYSTEM")
    assert budget.question == question

def test_the_oldest_turns_go_before_any_source_does():
    history = [Turn("user", f"q{i} " * 30) for i in range(6)]
    budget = fit("SYSTEM", ["source " * 10], "question", history,
                 num_ctx=200, answer_tokens=50)
    assert budget.dropped_turns > 0
    assert budget.dropped_sources == 0

def test_the_lowest_ranked_source_goes_before_the_best_one():
    sources = [f"source{i} " * 40 for i in range(4)]
    budget = fit("SYSTEM", sources, "question", [], num_ctx=300, answer_tokens=50)
    assert "source0" in budget.system
    assert "source3" not in budget.system
    assert budget.dropped_sources >= 1

def test_one_oversized_source_keeps_its_head_and_its_tail():
    """The head is the citation and the question; the tail is the mark scheme."""
    source = "\n".join(["CITATION 9700/22"] + [f"middle {i}" for i in range(200)]
                       + ["Mark scheme: the answer"])
    budget = fit("SYSTEM", [source], "question", [], num_ctx=200, answer_tokens=50)
    assert "CITATION 9700/22" in budget.system
    assert "Mark scheme: the answer" in budget.system
    assert "[...]" in budget.system
    assert budget.trimmed_sources == 1

def test_the_token_estimate_is_an_upper_bound():
    """It may cut early. It may never overrun the window."""
    for text in ("a b c", "hello world", "x" * 100, "one two three four five"):
        assert approx_tokens(text) >= len(text.split())

# -------------------------------------------------------------- the calculator

@pytest.mark.parametrize("expression, expected", [
    ("2 + 3 * 4", 14),
    ("(0.60 * 9.81) / 0.80", pytest.approx(7.3575)),
    ("12 × 4", 48),
    ("10⁻³", pytest.approx(0.001)),
    ("2 ** 10", 1024),
])
def test_arithmetic_is_evaluated_not_guessed(expression, expected):
    assert calc.evaluate(expression).value == expected

@pytest.mark.parametrize("expression", [
    "__import__('os').system('ls')", "open('/etc/passwd')", "x + 1",
    "(1).__class__", "[1,2][0]", "1/0", "2 ** 999",
])
def test_anything_that_is_not_arithmetic_is_refused(expression):
    with pytest.raises(calc.NotArithmetic):
        calc.evaluate(expression)

@pytest.mark.parametrize("value, figures, expected", [
    (7.3575, 3, "7.36"), (0.000123456, 2, "1.2e-04"), (1234.5, 2, "1200"),
    (0.0, 3, "0"), (2.36e-6, 3, "2.36e-06"),
])
def test_significant_figures_are_applied_as_the_question_asks(value, figures, expected):
    assert calc.format_sig(value, figures) == expected

def test_the_question_says_how_many_figures():
    assert calc.requested_figures("Give your answer to 3 significant figures.") == 3
    assert calc.requested_figures("Answer to 2 s.f.") == 2
    assert calc.requested_figures("Calculate the force.") is None

def test_the_tutor_hands_the_model_a_computed_number():
    done = compute("Calculate 0.60 * 9.81 / 0.80 to 3 significant figures.", [])
    assert done and done[0].endswith("7.36")

# -------------------------------------------------------------- follow-ups

@pytest.mark.parametrize("question, expected", [
    ("why?", True), ("and in plants?", True), ("explain further", True), ("more", True),
    ("Define pathogen. [1]", False),
    ("State the function of the ribosome.", False),
    ("Why does water move up the xylem against gravity?", False),
])
def test_a_follow_up_is_recognised_conservatively(question, expected):
    assert is_follow_up(question, has_history=True) is expected

def test_the_first_question_in_a_chat_is_never_a_follow_up():
    assert is_follow_up("why?", has_history=False) is False

def test_a_follow_up_is_searched_together_with_the_question_before_it():
    history = [Turn("user", "Explain how water moves through the xylem."),
               Turn("assistant", "...")]
    assert search_query("why?", history).startswith("Explain how water moves")
    assert search_query("Define pathogen. [1]", history) == "Define pathogen. [1]"

# ------------------------------------------------------------------ the tutor

def test_an_uncovered_question_still_streams_and_carries_the_grade(filled, embedder,
                                                                   llm, make_settings):
    settings = make_settings()
    tutor = Tutor(Retriever(filled, embedder, settings), llm, settings)
    answer = tutor.ask("how do I bake sourdough bread with a starter", Subject.BIOLOGY)
    assert answer.coverage is Coverage.NONE
    assert answer.citations == []
    assert "no match" in flat(llm.last_system)
    # No extracts section at all, rather than an empty one under a heading.
    assert "\nEXTRACTS" not in llm.last_system

def test_a_covered_question_puts_the_extracts_in_the_prompt(filled, embedder, llm,
                                                            make_settings):
    settings = make_settings()
    tutor = Tutor(Retriever(filled, embedder, settings), llm, settings)
    answer = tutor.ask("explain how water moves through the xylem in a plant",
                       Subject.BIOLOGY)
    assert answer.coverage is Coverage.STRONG
    assert answer.citations
    assert "EXTRACTS" in llm.last_system
    assert "[1]" in llm.last_system

def test_the_answer_reports_what_the_budget_cost(filled, embedder, llm, make_settings):
    settings = make_settings(OLLAMA_NUM_CTX="2048", BIOBOT_ANSWER_TOKENS="1024")
    tutor = Tutor(Retriever(filled, embedder, settings), llm, settings)
    answer = tutor.ask("explain how water moves through the xylem in a plant",
                       Subject.BIOLOGY)
    assert answer.prompt_tokens > 0
    assert answer.dropped_turns == 0
