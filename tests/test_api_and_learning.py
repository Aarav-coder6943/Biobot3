"""The API, the database, and the loop that makes a fix change the next answer.

The last of those is the whole point of corrective RAG, so it is tested end to end:
ask, get it wrong, write what it should have said, and ask again -- the correction must
come back first, with no re-ingest and no retraining in between.
"""
from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from biobot.api.app import create_app, serve
from biobot.api.deps import Services
from biobot.db.models import CorrectionStatus
from biobot.index.chunker import content_hash
from biobot.index.store import Store
from biobot.learn.corrections import publish_correction
from biobot.models import Chunk, ChunkKind, Coverage, Subject
from biobot.retrieve.retriever import Retriever
from biobot.tutor.agent import Tutor

def chunk(cid: str, text: str, subject: str = "biology") -> Chunk:
    meta = Chunk.clean_metadata({"paper_id": cid.split(":")[0], "subject": subject,
                                 "kind": ChunkKind.QUESTION_PAPER, "citation": cid,
                                 "marks": 3, "command_word": "Explain", "start_page": 4,
                                 "end_page": 4, "has_mark_scheme": True})
    meta["content_hash"] = content_hash(text, meta)
    return Chunk(id=cid, text=text, search_text=text, metadata=meta)

@pytest.fixture
def client(make_settings, embedder, llm, tmp_path):
    settings = make_settings()
    store = Store(settings.db_dir, settings.collection, embedder.model_name)
    store.sync_paper("bio", [
        chunk("bio:1", "explain how water moves through the xylem in a plant"),
        chunk("bio:2", "describe the structure of a chloroplast and its membranes"),
    ], embedder.embed)

    from biobot.db.repo import Repo
    settings.var_dir.mkdir(parents=True, exist_ok=True)
    repo = Repo(settings.db_url)
    retriever = Retriever(store, embedder, settings)
    services = Services(settings=settings, store=store, embedder=embedder, repo=repo,
                        tutor=Tutor(retriever, llm, settings), llm=llm)

    with TestClient(create_app(settings, services=services)) as test_client:
        yield test_client

def read_sse(response) -> list[tuple[str, object]]:
    out = []
    for frame in response.text.split("\n\n"):
        if not frame.strip():
            continue
        name = next((l[6:].strip() for l in frame.splitlines() if l.startswith("event:")), None)
        data = "\n".join(l[5:].lstrip(" ") for l in frame.splitlines() if l.startswith("data:"))
        if name:
            out.append((name, json.loads(data)))
    return out

def ask(client, question: str, subject: str = "biology", chat_id: int | None = None):
    response = client.post("/api/chat", json={"question": question, "subject": subject,
                                              "chat_id": chat_id})
    assert response.status_code == 200, response.text
    events = read_sse(response)
    done = next(payload for name, payload in events if name == "done")
    return events, done

# ------------------------------------------------------------------ the stream

def test_an_answer_streams_token_by_token_and_ends_with_the_grade(client):
    events, done = ask(client, "explain how water moves through the xylem in a plant")
    names = [name for name, _ in events]
    assert names[0] == "start" and names[-1] == "done"
    assert names.count("token") > 1, "the answer arrived in one piece, not as a stream"
    assert done["coverage"] == "strong"
    assert done["coverage_label"] == "close match"
    assert done["chunk_ids"]

def test_the_grade_is_on_every_answer_including_a_refusal(client):
    _, done = ask(client, "how do I bake sourdough bread with a starter")
    assert done["coverage"] == "none"
    assert done["chunk_ids"] == []
    assert done["citations"] == []

def test_the_subject_is_a_filter_so_a_chat_cannot_change_it(client):
    _, done = ask(client, "explain how water moves through the xylem in a plant")
    response = client.post("/api/chat", json={"question": "and in chemistry?",
                                              "subject": "chemistry",
                                              "chat_id": done["chat_id"]})
    assert response.status_code == 409
    assert "start a new chat" in response.json()["detail"]

def test_asking_in_a_chat_that_does_not_exist_is_a_404(client):
    response = client.post("/api/chat", json={"question": "why?", "subject": "biology",
                                              "chat_id": 999})
    assert response.status_code == 404

def test_the_subject_is_required(client):
    assert client.post("/api/chat", json={"question": "why?"}).status_code == 422
    assert client.post("/api/chat", json={"question": "why?",
                                          "subject": "geography"}).status_code == 422

# -------------------------------------------------------------- chats persist

def test_a_chat_is_read_back_from_the_database_not_from_the_server(client):
    _, done = ask(client, "explain how water moves through the xylem in a plant")
    chat_id = done["chat_id"]

    listed = client.get("/api/chats").json()
    assert [c["id"] for c in listed] == [chat_id]
    assert listed[0]["messages"] == 2

    chat = client.get(f"/api/chats/{chat_id}").json()
    assert [m["role"] for m in chat["messages"]] == ["user", "assistant"]
    # The grade the answer was written under survives into the history.
    assert chat["messages"][1]["coverage"] == "strong"
    assert chat["messages"][1]["chunk_ids"]

def test_a_follow_up_stays_in_the_same_chat(client):
    _, first = ask(client, "explain how water moves through the xylem in a plant")
    _, second = ask(client, "why?", chat_id=first["chat_id"])
    assert second["chat_id"] == first["chat_id"]
    chat = client.get(f"/api/chats/{first['chat_id']}").json()
    assert len(chat["messages"]) == 4

def test_deleting_a_chat_removes_its_messages(client):
    _, done = ask(client, "explain how water moves through the xylem in a plant")
    assert client.delete(f"/api/chats/{done['chat_id']}").status_code == 200
    assert client.get("/api/chats").json() == []
    assert client.get(f"/api/chats/{done['chat_id']}").status_code == 404

# ------------------------------------------------------------- source cards

def test_a_source_card_shows_the_question_and_never_the_search_text(client):
    _, done = ask(client, "explain how water moves through the xylem in a plant")
    card = client.get(f"/api/sources/{done['chunk_ids'][0]}").json()
    assert card["citation"]
    assert card["subject"] == "biology"
    assert "xylem" in card["text"]
    assert card["marks"] == 3 and card["command_word"] == "Explain"
    assert card["pages"] == "page 4"
    assert "search_text" not in card and "embedding" not in card

def test_a_source_that_is_gone_is_a_404(client):
    assert client.get("/api/sources/bio:999").status_code == 404

# ---------------------------------------------------------------- feedback

def test_a_rating_is_saved_and_comes_back_with_the_chat(client):
    _, done = ask(client, "explain how water moves through the xylem in a plant")
    response = client.post("/api/feedback", json={"message_id": done["message_id"],
                                                  "rating": "down"})
    assert response.json()["ok"] is True
    chat = client.get(f"/api/chats/{done['chat_id']}").json()
    assert chat["messages"][1]["rating"] == "down"

def test_a_second_rating_replaces_the_first(client):
    _, done = ask(client, "explain how water moves through the xylem in a plant")
    for rating in ("down", "up"):
        client.post("/api/feedback", json={"message_id": done["message_id"],
                                           "rating": rating})
    chat = client.get(f"/api/chats/{done['chat_id']}").json()
    assert chat["messages"][1]["rating"] == "up"

def test_a_bad_rating_is_refused(client):
    _, done = ask(client, "explain how water moves through the xylem in a plant")
    response = client.post("/api/feedback", json={"message_id": done["message_id"],
                                                  "rating": "sideways"})
    assert response.status_code == 422

# -------------------------------------------- the loop: a fix changes the next ask

def test_an_approved_fix_is_retrieved_first_on_the_very_next_question(client):
    """The learning half of corrective RAG, end to end. No re-ingest, no retraining:
    the store learns and the next ask sees it."""
    question = "explain how water moves through the xylem in a plant"
    _, first = ask(client, question)
    assert first["used_correction"] is False

    saved = client.post("/api/feedback", json={
        "message_id": first["message_id"],
        "correction": "explain how water moves through the xylem in a plant: "
                      "water is pulled up by transpiration from the leaves",
    }).json()
    assert saved["status"] == "approved"          # BIOBOT_AUTO_APPROVE defaults to true
    assert saved["chunk_id"].startswith("correction:")

    _, second = ask(client, question)
    assert second["used_correction"] is True
    assert second["chunk_ids"][0] == saved["chunk_id"]

def test_with_auto_approve_off_a_fix_waits_for_a_human(client):
    # Settings is frozen on purpose; this is the test reaching past that, deliberately.
    object.__setattr__(client.app.state.services.settings, "auto_approve", False)

    question = "explain how water moves through the xylem in a plant"
    _, first = ask(client, question)
    saved = client.post("/api/feedback", json={"message_id": first["message_id"],
                                               "correction": "water is pulled up by "
                                                             "transpiration"}).json()
    assert saved["status"] == CorrectionStatus.PENDING.value
    assert saved["chunk_id"] is None

    _, second = ask(client, question)
    assert second["used_correction"] is False

    pending = client.get("/api/admin/corrections?status=pending").json()
    assert [c["id"] for c in pending] == [saved["correction_id"]]

    approved = client.post(f"/api/admin/corrections/{saved['correction_id']}/approve").json()
    assert approved["status"] == "approved" and approved["chunk_id"]

    _, third = ask(client, question)
    assert third["used_correction"] is True

def test_re_approving_a_correction_updates_the_same_chunk(repo, store, embedder):
    correction = repo.add_correction("biology", "a question", "the first wording",
                                     auto_approve=True)
    first = publish_correction(correction, store, embedder.embed, repo)
    correction.text = "the second wording"
    second = publish_correction(correction, store, embedder.embed, repo)
    assert first == second
    assert store.count() == 1
    assert "second wording" in store.get(first).text

def test_a_pending_correction_is_never_published(repo, store, embedder):
    correction = repo.add_correction("biology", "q", "t", auto_approve=False)
    with pytest.raises(ValueError):
        publish_correction(correction, store, embedder.embed, repo)
    assert store.count() == 0

# ------------------------------------------------------------------- status

def test_status_reports_what_is_indexed_and_how_it_is_graded(client):
    status = client.get("/api/status").json()
    assert status["chunks"] == 2
    assert status["sim_strong"] == 0.50 and status["sim_weak"] == 0.30
    assert status["subjects"] == ["biology", "chemistry", "physics"]
    assert status["embed_model"]

# --------------------------------------------------------------- localhost only

def test_serving_on_anything_but_localhost_is_refused(make_settings):
    settings = make_settings(BIOBOT_HOST="0.0.0.0")
    with pytest.raises(ValueError) as error:
        serve(settings)
    assert "localhost only" in str(error.value)

@pytest.mark.parametrize("host", ["127.0.0.1", "localhost"])
def test_localhost_is_allowed(make_settings, host, monkeypatch):
    settings = make_settings(BIOBOT_HOST=host)
    started = {}
    monkeypatch.setattr("uvicorn.run", lambda app, **kw: started.update(kw))
    serve(settings)
    assert started["host"] == host

# ------------------------------------------------------------------ the repo

def test_every_row_carries_a_user_id(repo):
    chat_id = repo.create_chat("biology", "a question")
    message_id = repo.add_message(chat_id, "user", "a question")
    repo.rate(message_id, "up")
    correction = repo.add_correction("biology", "q", "t", auto_approve=True)
    repo.add_eval_run("holdout", "m", "e", 1, 1, {})

    with repo.session() as session:
        from biobot.db.models import Chat, Correction, EvalRun, Feedback, Message
        for model in (Chat, Message, Feedback, Correction, EvalRun):
            for row in session.query(model).all():
                assert row.user_id == "local"

def test_a_chat_belonging_to_someone_else_is_not_returned(repo):
    chat_id = repo.create_chat("biology", "mine", user_id="someone")
    assert repo.get_chat(chat_id, user_id="local") is None
    assert repo.get_chat(chat_id, user_id="someone") is not None

def test_history_is_limited_to_the_turns_asked_for(repo):
    chat_id = repo.create_chat("biology", "a question")
    for i in range(10):
        repo.add_message(chat_id, "user", f"q{i}")
        repo.add_message(chat_id, "assistant", f"a{i}")
    assert len(repo.history(chat_id, turns=3)) == 6
    assert repo.history(chat_id, turns=3)[0]["content"] == "q7"
    assert repo.history(chat_id, turns=0) == []
