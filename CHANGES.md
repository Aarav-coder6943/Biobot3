# CHANGES

What moved, and what breaking it did. The entries that matter are the ones with a
measurement attached.

## v3 — the corrective build

Steps 3 to 8 of the build order: ingest, index, retrieve, tutor, database, API, web,
learning and evals.

### Kept from v2

Line geometry, portrait rotation, page identity, event segmentation, `pair_key` linking,
the dual text, normalised MiniLM vectors, Chroma and Ollama. These were measured and they
work.

### Replaced

**The ungraded retrieve-and-hope path.** v2 retrieved, stuffed the prompt and generated.
v3 grades the set first and may refuse. "The papers do not cover that" is now a real
answer rather than a failure to produce one.

**Nothing was learned from a correction.** v3 writes an approved fix back into the same
collection as a `kind=correction` chunk, and it ranks first on the next ask in that
subject. No re-ingest, no retraining.

### Fixed, with what the bug cost

**A part's last answer line was deleted.** When the final answer line (dots plus `[3]`)
fell at the top of the next page, `clean` matched it against the running-header test —
same shape, same height, on several pages — and dropped it. Losing the mark tag loses the
part, because a part is a leaf exactly when a mark tag closes it. **Three of the
seventeen questions in `9700_s98_22` vanished.** Fixed by excluding dotted lines, mark
tags and the paper's own structure from the header test (`clean.py:_structural`).

**The same test ate question numbers and option letters.** A bold `1` at the top of page 2
is in the header band and reads as a page number; the last option of the last question on
a page (`D  6`) is in the footer band and reads as one too. Both are content. Fixed by
`_body_columns`: a paper sets its content on a few x positions and nothing printed
*around* the content ever starts on one, so a line on a body column is never printing.

**Short lines were dropped as figure labels.** `NaOH(aq).` is short, and it is the answer
to the question. v2 dropped it. v3 treats a short line as a figure label only when it is
printed on a drawing — and keeps it as a label rather than deleting it, so the source card
can show the crop with its words.

**`answer = ...... unit` lines ended up in the part text.** Now classified as answer space
and excluded from the text, while still counting towards the part's page range — which is
how `2(b)` correctly spans pages 2 to 3.

**Superscripts were folded onto the line.** NFKC normalisation turned `Mn²⁺` into `Mn2+`
and `NH₄⁺` into `NH4+`. A charge written above the line is not the same thing as a charge
written on it, and the mark scheme wants the one the paper printed. The whole
superscript/subscript block is now held back from the fold.

**Chemistry, physics and MCQ had no parser at all.** v2 had biology only. v3 has one
parser per layout over a shared table finder, and the router picks by what the table looks
like rather than by the syllabus number.

**`A` was read as "accept" in the middle of a sentence.** A case-blind match turned
`a shared pair of electrons in which both` into an accept ruling and hid the mark point
inside the guidance. The single-letter codes are now matched in upper case only, and the
body has to start with a word, so `A = T = 30% so A + T = 60%` stays the working it is.

**A chart's gridlines were read as a data table.** The table finder follows drawn lines,
and an oxygen dissociation curve is drawn lines in a rectangle; the chunk came out holding
a page of empty pipes. Across the fixtures a real table is at least 87% full and a
figure's grid at most 16%, so the fill ratio separates them. Position does not: a ruled
table is itself drawn with lines, so testing for overlap with a drawing rejected the real
ones too.

**The hidden attribute did nothing in the web app.** `display: flex` on `.cards` and
`display: grid` on `.fixer` both beat `hidden`'s own `display: none`, so the sources panel
and the fix box were open before anything had been asked.

**The API dependency had no type annotation.** `def services(request)` without
`: Request` made FastAPI read `request` as a query parameter, and **every endpoint**
answered 422 asking the caller to supply one. Caught by the first API test written.

### Measured, and therefore pinned

**`similarity = 1 - distance`.** A rewrite once used `1 - distance/2`, the squared-L2
formula. It inflated every score: an off-topic question at a true 0.24 scored 0.62 and
read as "strong", so `"not covered by your past papers"` could never fire.

**MMR at λ = 0.7, k = 4.** Plain top-k returned sibling parts sharing one long stem — 36
of 38 near-duplicate pairs were siblings — so 3 of 4 slots held about 1.8 distinct
questions. At λ = 0.7 the target was found 20 times out of 20 with 3.4 distinct questions.
At λ = 0.5 the novelty term starts displacing the right answer.

**Bands, not a cutoff.** In-scope top scores ran 0.37–0.90 and out-of-scope 0.11–0.40.
The ranges overlap, so no single threshold separates them; the band is a judgement the
model is told about, and `none` sends no chunks at all.

**The context budget is enforced here, not by Ollama.** Ollama cuts an over-long prompt
from the front, and in a RAG prompt the front is the system prompt. A measured 1142-token
prompt in a 512-token window was answered from its last 258 tokens — confidently, and
with the instructions deleted.

**`approx_tokens` is an upper bound.** Measured worst case was 1.83 word-pieces per word,
so 2.0 cuts early sometimes and overruns never.

**The physics wrap threshold cannot be a width.** Physics marks nothing at the end of a
line, and measured on the fixtures a line that had wrapped came as little as 1.5% short of
its column edge while a line that finished a point came as little as 2.7% short — they
overlap, so any threshold is wrong about something. The codes in the Marks column give the
number of points instead, and the geometry only ranks which gaps to close. That took the
mark schemes from 431/453 answer lines to 453/453.

### Known limits left visible

See the README. In short: the chemistry, physics and MCQ parsers have only met generated
papers; landscape mark schemes and sub-parts are implemented but have no fixture behind
them; the coverage thresholds were measured on Biology; there is no OCR; notes are PDF;
answer quality is unmeasured in Chemistry and Physics; and the written-answer eval rule is
blunt on purpose and reports points matched, never a mark.
