# How a question travels through biobot

Three flows: ingest writes chunks once per PDF, ask answers one question, correct writes
a fix back into the store. Everything speaks the types in `models.py`.

## A. Ingest, once per PDF

```
data/raw/<subject>/*.pdf
        |
   discover ....... names and folders only; never opens a file
        |           pairs 9700_s22_qp_22 with 9700_s22_ms_22 on the pair key
   extract ........ PyMuPDF -> Lines with position, size, bold, rotation, table
        |           rotation_matrix applied once, so a landscape scheme reads portrait
   clean .......... each Line gets a role: text / answer_space / mark_tag / total /
        |           figure_label / caption. Printing is dropped. Pages are emptied,
        |           never removed, so page numbers still match the PDF
   segment ........ segment_qp   a stream of layout events -> Question -> Part
        |           segment_mcq  one part per question, with options A-D
        |           segment_notes  headings by font size -> sections
   ms/ ............ base.py finds the answer table and supplies the geometry;
        |           bio / chem / phys / mcq decode the notation
   link ........... each row onto its leaf part, by part id (or through a
        |           compilation's printed ref). Reports missing, unused, mismatched
   figures ........ crops what sits beside "Fig. n.n" into data/figures/,
        |           flags raster, reads nothing
   chunker ........ one chunk per answerable part, two texts, stable id, content hash
        |
   embed + store .. search_text -> normalised vector -> Chroma collection as_stem_v3
```

`pipeline.py` runs this per file and returns a report. One bad PDF is reported and
skipped; it keeps the chunks it already had. A PDF that disappeared loses its chunks.

### The dual text, which everything else rests on

MiniLM reads 256 word-pieces and silently ignores the rest. Embed a whole chunk and the
mark scheme falls off the end — present in the store, shown to the model, invisible to
search, with nothing anywhere saying so. So:

| | what it is | what is in it |
| --- | --- | --- |
| `text` | what the model reads | citation, stem, tables, the part, marks, mark points, guidance |
| `search_text` | what gets embedded | the part's own words first, then nearby context, cut to fit |

The part leads `search_text` because the part says what is being asked; the stem is
shared by every sibling of the question.

## B. Ask

```
browser ---POST /api/chat--> api/routes/chat.py
                                 |
                       repo.history()  (the server holds no chat state)
                                 |
                          tutor/agent.py
                                 |
          +----------------------+----------------------+
          |                                             |
  retrieve/retriever.py                          tutor/calc.py
   1 embed the question                      arithmetic, in Python,
   2 filter to the subject                   so the model is not
   3 corrections first                       trusted with the sum
   4 overfetch 3x, MMR 0.7, keep 4
   5 grade: strong / weak / none
          |
          +--> tutor/prompts.py   common.md + <subject>.md + mcq.md + the grade's file
          |
          +--> tutor/context.py   fit it: system and question never cut, oldest turns
          |                       first, then the lowest-ranked source, then trim a
          |                       single oversized source in the middle
          |
       tutor/llm.py --> Ollama --> tokens
          |
   SSE: start -> token... -> done (text, grade, similarity, citations)
          |
   repo.add_message()      the pair goes back to the database
```

A follow-up ("why?") is prefixed with the previous question **for retrieval only**, and
is graded again. There is no continuation path that skips retrieval and keeps answering
under a grade decided three questions ago.

If the grade is `none`, no sources enter the prompt and the coverage rules make the
refusal the job of the reply.

## C. Correct

```
"Fix this answer" --> POST /api/feedback --> repo.add_correction()
                                                   |
                                 pending  <---------+---------> approved
                                    |                               |
                        POST /api/admin/corrections/{id}/approve    |
                                    +---------------+---------------+
                                                    |
                                      learn/corrections.py
                                                    |
                            same collection, kind=correction, same subject
                                                    |
                            the next ask in that subject retrieves it first
```

The chunk id is derived from the correction's row id, so re-approving an edited
correction updates the same chunk instead of leaving the old wording beside the new.

With `BIOBOT_AUTO_APPROVE=true` — the local default, for one person on their own laptop
— a fix skips straight to approved. Turn it off the moment anyone else can reach the app.

## Where the state lives

| | where | notes |
| --- | --- | --- |
| chunks + vectors | `vector_db/` (Chroma) | one collection, pinned to the embedding model |
| chats, messages, feedback, corrections, eval runs | `var/biobot.db` (SQLite) | `repo.py` is the only SQL |
| parsed papers | `data/processed/*.json` | so a parse can be read without opening Chroma |
| cropped figures | `data/figures/*.png` | served at `/figures/...` for the source cards |
| eval cases and runs | `var/eval/` | `holdout.jsonl` is the only one that scores |

The server itself holds the store, the embedder and the tutor — built once at startup —
and nothing else. Restarting it loses nothing.

## Why each piece is split where it is

- **`models.py` is the one data language.** Every stage reads and writes those types, so
  each stage is testable alone and no stage can invent structure an earlier one dropped.
- **`ms/base.py` supplies geometry; the subject parsers supply notation.** The three
  sciences do not share a notation, and examiner notation is the product.
- **`repo.py` is the only SQL.** That is what makes "every row has a user_id" a rule that
  can be enforced rather than a habit.
- **`embed.py` owns the only truncation.** A second place that quietly cuts a text is a
  vector nobody can account for.
- **The retriever grades; the tutor obeys.** If the grade could be argued with by a
  prompt, none of the rest would mean anything.
