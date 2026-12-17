# Biobot 3

A local tutor for Cambridge AS Biology (9700), Chemistry (9701) and Physics (9702),
grounded in past papers and their mark schemes.

Everything runs on your own machine: the LLM through [Ollama](https://ollama.com), the
embeddings through sentence-transformers. No API key, and no paper text ever leaves the
laptop.


## Screenshots

![biobot - past-paper tutor web app](docs/screenshots/biobot3.png)

## Why it is built this way

A general chatbot answers AS questions in its own words. An examiner marks against a
mark scheme. So the bot answers only from the papers you give it: every answer cites the
paper it came from (`9700/22/M/J/22 Q3(b)(ii)`), and the mark points for a part travel
with the question text, so the wording a student reads is the wording that earns marks.

It is **corrective RAG**, not retrieve-and-hope. Two things make it that:

**Retrieval is graded before the model is trusted.** Every question is scored against the
papers first, and the grade decides what may be said:

| grade | similarity | what the tutor does |
| --- | --- | --- |
| close match | ≥ `BIOBOT_SIM_STRONG` (0.50) | answers in the mark scheme's words, and cites it |
| loose match | ≥ `BIOBOT_SIM_WEAK` (0.30) | answers only the overlap, and says the match is partial |
| no match | below that | says the papers do not cover it, and **sends no sources at all** |

Generation is not allowed to begin until the set has a grade, and no prompt can relax
it. "No match" is a real answer here, not a failure to find one.

**An approved fix changes the next question.** When an answer is wrong, you write what it
should have said. That text is embedded into the same collection as a correction chunk,
and the next question on that topic retrieves it first. The model's weights never
change — the store learns.

## Status

Steps 1 to 7 of the build are done: the ingest pipeline, the index, the retriever and
its grader, the tutor, the database, the API, the web app, the learning write-back and
the evals. 324 tests, no network and no model needed to run them.

| module | what it does |
| --- | --- |
| `biobot.config` | every setting, read once from `.env` / the environment |
| `biobot.models` | the data contract each pipeline stage reads and writes |
| `biobot.ingest` | discover → extract → clean → segment → mark scheme → link → figures |
| `biobot.index` | the dual-text chunker, the embedder, the Chroma store |
| `biobot.retrieve` | the subject filter, MMR, and the coverage grade |
| `biobot.tutor` | prompts, the token budget, the calculator, the Ollama stream |
| `biobot.db` | chats, messages, feedback, corrections, eval runs |
| `biobot.api` | the localhost FastAPI app and its SSE stream |
| `biobot.learn` | an approved correction becomes a chunk |
| `biobot.evals` | scoring, on held-out papers only |

The parsers are checked part by part against the generated papers' ground truth: 453
written parts, 270 multiple-choice questions and 723 mark-scheme rows, all exact. See
[Known limits](#known-limits) for what that does **not** prove.

## Install

Python 3.11 or newer.

```sh
python3 -m venv .venv
source .venv/bin/activate
pip install -e ".[dev]"      # drop [dev] if you are not running the tests
ollama pull qwen2.5:14b
```

## Use

```sh
biobot init                               # create the data folders
biobot config                             # print every setting as it resolved
biobot ingest                             # read the PDFs and index them
biobot ask --subject biology "Explain how water moves through xylem. [3]"
biobot ask --subject physics              # a conversation; `clear` forgets it
biobot serve                              # the web app, on localhost
biobot eval                               # score the held-out papers
pytest                                    # 324 tests, no network, no model
```

Put your own PDFs in the folder for their subject, named the way Cambridge names them:

```
data/raw/biology/      9700_s22_qp_22.pdf and its scheme 9700_s22_ms_22.pdf
data/raw/chemistry/    9701_*.pdf
data/raw/physics/      9702_*.pdf
data/notes/<subject>/  your own notes, any name, PDF only
```

AS Paper 1 (components 11–13, multiple choice) and Paper 2 (21–23, written) are the
papers handled; practical (3×) and A2 papers are skipped with a warning.

A file that cannot be read is reported and skipped. It never stops the run, and it never
loses the chunks it already had — only a PDF you actually deleted loses those.

## The web app

`biobot serve`, then <http://127.0.0.1:8000>. Three files, no build step.

- A subject picker. That choice is the retrieval filter, not a hint in the prompt.
- The answer streams in as it is written, with the grade shown beside it.
- Citations open source cards: the original question, its mark scheme, its figure. They
  print cleanly.
- Thumbs up/down and a "Fix this answer" box. With `BIOBOT_AUTO_APPROVE=true` (the local
  default) a fix is used on the very next question.
- Earlier chats reload from the database. The server holds no chat state.

It binds to localhost and refuses to start on any other host. Going online is a
different product: it needs logins, rate limits, a copyright decision and a GPU host,
and none of that is in this build.

## Configuration

Copy `.env.example` to `.env` and change what you need — every setting is optional and
the defaults work as they are. The ones worth knowing about:

| setting | default | why you would change it |
| --- | --- | --- |
| `OLLAMA_MODEL` | `qwen2.5:14b` | a smaller model on a smaller machine |
| `OLLAMA_NUM_CTX` | `8192` | a prompt past the window is cut silently, from the front |
| `EMBED_MODEL` | `all-MiniLM-L6-v2` | changing it needs `biobot ingest --reset` |
| `BIOBOT_TOP_K` | `4` | how many chunks the LLM is given per question |
| `BIOBOT_SIM_STRONG` / `_WEAK` | `0.50` / `0.30` | the coverage bands. See the limits below |
| `BIOBOT_AUTO_APPROVE` | `true` | set it **false** the moment anyone else can reach the app |
| `INCLUDE_SYNTHETIC` | `false` | index the generated practice papers too |

Relative paths in any `BIOBOT_*_DIR` resolve from the project root, not from the folder
you happen to run `biobot` in. A bad value fails when it is read, and the message names
the setting.

## Known limits

These are real and are left visible on purpose. An agent that "handles" one by guessing
has left the spec.

1. **The chemistry, physics and MCQ parsers have only met generated papers.**
   `segment_mcq`, `ms/chem`, `ms/phys` and `ms/mcq` are the likeliest files to change
   when real PDFs arrive. Test them on a real paper of each subject before trusting an
   answer built from one.
2. **Landscape mark schemes are handled but untested.** Real Cambridge schemes are
   landscape pages stored portrait with a 90° flag; `extract.py` rotates them, and every
   generated fixture is already portrait, so that path has no fixture behind it.
3. **Sub-parts are handled but untested.** `segment_qp` builds `3(b)(ii)` from the layout
   events, and no generated paper goes deeper than `3(b)`.
4. **The coverage thresholds were measured on Biology.** They belong to the embedding
   model. Change `EMBED_MODEL` and both have to be measured again.
5. **Text inside a raster figure is not read.** There is no OCR. Such figures are
   cropped, shown on the source card and flagged, and the answer must not pretend
   otherwise.
6. **Notes are PDF.** A `.docx` is skipped with a warning.
7. **Answer quality is unmeasured in Chemistry and Physics.** `qwen2.5:14b` may need
   replacing once those evals exist. The model is a setting, not the product.
8. **The written-answer eval rule is blunt.** A mark point counts when two thirds of its
   content words appear, so it under-counts a right answer written in other words. It is
   reported as points matched, never as a mark.

## Layout

```
src/biobot/
  config.py        Settings, read once and cached
  models.py        Subject, PaperCode, Paper, Question, Part, MarkScheme, Chunk, Coverage
  cli.py           the biobot command
  ingest/          discover, extract, clean, segment_qp/_mcq/_notes, ms/, link, figures, pipeline
  index/           chunker (dual text), embed, store
  retrieve/        retriever: subject filter, MMR, the coverage grade
  tutor/           agent, context (the token budget), prompts, calc, llm, prompts/*.md
  db/              SQLAlchemy models and repo.py, the only module that issues SQL
  api/             app, schemas, sse, deps, routes/
  learn/           an approved correction becomes a chunk
  evals/           split.json, cases, run, report
tests/             324 tests
tools/synthetic/   build_eval_cases.py
web/               index.html, static/app.js, static/style.css
data/raw/          source PDFs, one folder per subject   (never committed)
data/notes/        your own notes                        (never committed)
data/synthetic/    generated practice papers             (in git)
data/processed/    one parsed JSON per paper             (generated)
data/figures/      cropped figures                       (generated)
vector_db/         the Chroma store                      (generated)
var/               SQLite database, logs, eval output    (generated)
```

Source PDFs and notes stay out of git: Cambridge papers are copyrighted and notes are
personal. See `.gitignore`.

Further reading: [`docs/architecture.md`](docs/architecture.md) for how a question
travels through the system, [`AGENTS.md`](AGENTS.md) for the invariants any change has
to keep, and [`CHANGES.md`](CHANGES.md) for what moved and why.

---

**About the author:** I'm Aarav, a 15-year-old developer, and this project is one of my self-taught experiments. Found a bug or have an idea? Open an issue — I'd love to hear it.