"""chunker, embed and store: the dual text, the stable id, and the three store guarantees."""
from __future__ import annotations

import pytest

from biobot.index.chunker import (SEARCH_TOKEN_LIMIT, chunk_paper, content_hash,
                                  llm_text, search_text, trim_to_tokens)
from biobot.index.store import ModelMismatchError, Store
from biobot.models import (Chunk, DocKind, MarkPoint, Paper, Part, Question, Subject,
                           PaperType, parse_code)

def a_paper(**kw) -> Paper:
    part = Part(id="3(b)(ii)", label_path=["b", "ii"],
                text="Explain how complementary base pairing ensures accurate copying.",
                marks=2, command_word="Explain",
                stem_chain=["DNA replication is semi-conservative.", "Consider the strands."],
                start_page=4, end_page=5,
                mark_points=[MarkPoint(text="each base pairs with only one other",
                                       alternatives=["A pairs with T only"],
                                       notes=["I 'matching bases'"]),
                             MarkPoint(text="so each strand is a template")])
    question = Question(number=3, stem="DNA replication is semi-conservative.",
                        parts=[part], start_page=4, end_page=5)
    return Paper(source="9700_s22_qp_22.pdf", kind=DocKind.QUESTION_PAPER,
                 code=parse_code("9700_s22_qp_22"), page_count=8, questions=[question],
                 **kw)

def count(text: str) -> int:
    return len(text.split()) + 2

# ------------------------------------------------------------------- dual text

def test_the_model_reads_the_citation_the_marks_and_the_scheme():
    paper = a_paper()
    text = llm_text(paper, paper.questions[0], paper.parts()[0])
    assert text.startswith("9700/22/M/J/22 Q3(b)(ii) [2 marks]")
    assert "DNA replication is semi-conservative." in text
    assert "each base pairs with only one other" in text
    assert "also accept: A pairs with T only" in text
    assert "I 'matching bases'" in text

def test_what_is_embedded_leads_with_the_part_not_the_stem():
    """The part says what is being asked; the stem is shared by every sibling. Lead with
    the stem and four sibling parts embed almost identically."""
    part = a_paper().parts()[0]
    embedded = search_text(part, count)
    assert embedded.startswith("Explain how complementary base pairing")
    # the nearest context comes next, not the furthest
    assert embedded.index("Consider the strands.") < embedded.index("DNA replication")

def test_the_embedded_text_never_passes_the_model_limit():
    part = Part(id="1", label_path=[], text="word " * 400, marks=1, command_word=None,
                stem_chain=["context " * 400], start_page=1, end_page=1)
    embedded = search_text(part, count)
    assert count(embedded) <= SEARCH_TOKEN_LIMIT

def test_trimming_cuts_at_a_word_and_never_overshoots():
    text = " ".join(f"w{i}" for i in range(200))
    trimmed = trim_to_tokens(text, 20, count)
    assert count(trimmed) <= 20
    assert trimmed.split() == text.split()[:len(trimmed.split())]

def test_an_mcq_carries_its_options_and_key_but_not_a_mark_scheme_block():
    part = Part(id="7", label_path=[], text="Which protein forms microtubules?", marks=1,
                command_word=None, stem_chain=[], start_page=2, end_page=2,
                options={"A": "tubulin", "B": "actin", "C": "keratin", "D": "collagen"},
                key="A", ms_text="A")
    question = Question(number=7, stem=part.text, parts=[part], start_page=2, end_page=2)
    paper = Paper(source="9700_s22_qp_12.pdf", kind=DocKind.QUESTION_PAPER,
                  code=parse_code("9700_s22_qp_12"), page_count=10, questions=[question])
    text = llm_text(paper, question, part)
    assert "A  tubulin" in text and "Key: A" in text
    assert "Mark scheme:" not in text

# -------------------------------------------------------------------- the id

def test_the_id_is_the_paper_plus_the_part_so_a_re_ingest_updates():
    chunks = chunk_paper(a_paper(), count)
    assert [c.id for c in chunks] == ["9700_s22_qp_22:3(b)(ii)"]
    again = chunk_paper(a_paper(), count)
    assert again[0].id == chunks[0].id
    assert again[0].metadata["content_hash"] == chunks[0].metadata["content_hash"]

def test_the_hash_covers_the_text_and_the_metadata():
    base = {"subject": "biology", "marks": 2}
    assert content_hash("a", base) == content_hash("a", {**base, "content_hash": "x"})
    assert content_hash("a", base) != content_hash("b", base)
    assert content_hash("a", base) != content_hash("a", {**base, "marks": 3})

def test_every_chunk_carries_a_subject_for_the_retriever_to_filter_on():
    for chunk in chunk_paper(a_paper(), count):
        assert chunk.metadata["subject"] == "biology"
        assert chunk.metadata["synthetic"] is False
        assert chunk.metadata["content_hash"]

def test_chroma_metadata_never_holds_none_or_a_list():
    cleaned = Chunk.clean_metadata({"a": None, "b": ["x", "y"], "c": Subject.BIOLOGY,
                                    "d": 3, "e": True})
    assert "a" not in cleaned
    assert cleaned == {"b": "x | y", "c": "biology", "d": 3, "e": True}

# ------------------------------------------------------------------- the store

def chunk(cid: str, text: str, paper_id: str, subject: str = "biology") -> Chunk:
    meta = Chunk.clean_metadata({"paper_id": paper_id, "subject": subject})
    meta["content_hash"] = content_hash(text, meta)
    return Chunk(id=cid, text=text, search_text=text, metadata=meta)

def test_re_ingesting_the_same_paper_updates_and_never_duplicates(store, embedder):
    chunks = [chunk("p:1", "one", "p"), chunk("p:2", "two", "p")]
    first = store.sync_paper("p", chunks, embedder.embed)
    assert (first.added, first.updated, first.skipped, first.deleted) == (2, 0, 0, 0)

    second = store.sync_paper("p", chunks, embedder.embed)
    assert (second.added, second.updated, second.skipped) == (0, 0, 2)
    assert store.count() == 2

def test_a_changed_part_is_re_embedded_and_an_unchanged_one_is_not(store, embedder):
    store.sync_paper("p", [chunk("p:1", "one", "p"), chunk("p:2", "two", "p")],
                     embedder.embed)
    embedded: list[list[str]] = []

    def spy(texts):
        embedded.append(texts)
        return embedder.embed(texts)

    result = store.sync_paper("p", [chunk("p:1", "one", "p"),
                                    chunk("p:2", "two, corrected", "p")], spy)
    assert (result.updated, result.skipped) == (1, 1)
    assert embedded == [["two, corrected"]]

def test_a_parser_fix_leaves_no_stale_chunk_behind(store, embedder):
    """The old parser invented 1(c). The new one does not, and 1(c) must not stay
    retrievable just because nothing asked for it to be removed."""
    store.sync_paper("p", [chunk("p:1(a)", "a", "p"), chunk("p:1(c)", "invented", "p")],
                     embedder.embed)
    result = store.sync_paper("p", [chunk("p:1(a)", "a", "p")], embedder.embed)
    assert result.deleted == 1
    assert store.get("p:1(c)") is None
    assert store.count() == 1

def test_one_paper_never_touches_another(store, embedder):
    store.sync_paper("p", [chunk("p:1", "one", "p")], embedder.embed)
    store.sync_paper("q", [chunk("q:1", "one", "q")], embedder.embed)
    store.sync_paper("p", [], embedder.embed)
    assert store.get("q:1") is not None
    assert store.count() == 1

def test_the_collection_refuses_a_different_embedding_model(store, embedder, make_settings):
    store.sync_paper("p", [chunk("p:1", "one", "p")], embedder.embed)
    settings = make_settings()
    other = Store(settings.db_dir, settings.collection, "a-different-model")
    with pytest.raises(ModelMismatchError) as error:
        other.count()
    assert "ingest --reset" in str(error.value)

def test_reset_drops_the_collection(store, embedder, make_settings):
    store.sync_paper("p", [chunk("p:1", "one", "p")], embedder.embed)
    store.reset()
    assert store.count() == 0

def test_a_query_can_be_filtered_to_one_subject(store, embedder):
    store.sync_paper("bio", [chunk("bio:1", "the xylem carries water", "bio", "biology")],
                     embedder.embed)
    store.sync_paper("chem", [chunk("chem:1", "the xylem carries water", "chem", "chemistry")],
                     embedder.embed)
    vector = embedder.embed_query("the xylem carries water")
    hits = store.query(vector, 5, where={"subject": "chemistry"})
    assert [h.id for h in hits] == ["chem:1"]

def test_similarity_is_one_minus_distance(store, embedder):
    """Not 1 - distance/2. The squared-L2 formula inflates every score, and an off-topic
    question at a true 0.24 reads as 0.62 and grades 'strong'."""
    store.sync_paper("p", [chunk("p:1", "water potential in plant cells", "p")],
                     embedder.embed)
    vector = embedder.embed_query("water potential in plant cells")
    hit = store.query(vector, 1)[0]
    assert hit.similarity == pytest.approx(1.0, abs=1e-6)
