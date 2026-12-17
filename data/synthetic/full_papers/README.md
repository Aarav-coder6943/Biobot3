# biobot 3 - full-length mock AS papers (Biology 9700, Chemistry 9701, Physics 9702)

9 papers, each with its own mark scheme: **18 PDFs**, in the layout and length of real AS papers:
a 40-question Paper 1 and two Paper 2 sessions per subject, with covers, instructions, a data table,
page numbers, "[Turn over", and mark schemes in each subject's own format (biology `;` points, chemistry ticks
plus a Guidance column, physics mark codes, MCQ key grid).

**These are mock papers, not Cambridge papers.** Every question and mark scheme was written for this project and
every page says SYNTHETIC FIXTURE. The year is 98 (`9700_s98_qp_22.pdf`) so none can pass for a real paper.
Never revise from them as if they were examiner-approved.

## Contents

| subject | paper | session | question paper | mark scheme | questions | marks | pages (qp / ms) |
|---|---|---|---|---|---|---|---|
| biology | Paper 1 (MCQ) | May/June 2098 | `9700_s98_qp_12.pdf` | `9700_s98_ms_12.pdf` | 40 | 40 | 10 / 1 |
| biology | Paper 2 (written) | May/June 2098 | `9700_s98_qp_22.pdf` | `9700_s98_ms_22.pdf` | 17 | 49 | 7 / 3 |
| biology | Paper 2 (written) | Oct/Nov 2098 | `9700_w98_qp_21.pdf` | `9700_w98_ms_21.pdf` | 17 | 51 | 7 / 3 |
| chemistry | Paper 1 (MCQ) | May/June 2098 | `9701_s98_qp_12.pdf` | `9701_s98_ms_12.pdf` | 40 | 40 | 10 / 1 |
| chemistry | Paper 2 (written) | May/June 2098 | `9701_s98_qp_22.pdf` | `9701_s98_ms_22.pdf` | 17 | 74 | 10 / 4 |
| chemistry | Paper 2 (written) | Oct/Nov 2098 | `9701_w98_qp_21.pdf` | `9701_w98_ms_21.pdf` | 17 | 67 | 9 / 4 |
| physics | Paper 1 (MCQ) | May/June 2098 | `9702_s98_qp_12.pdf` | `9702_s98_ms_12.pdf` | 40 | 40 | 10 / 1 |
| physics | Paper 2 (written) | May/June 2098 | `9702_s98_qp_22.pdf` | `9702_s98_ms_22.pdf` | 17 | 59 | 8 / 3 |
| physics | Paper 2 (written) | Oct/Nov 2098 | `9702_w98_qp_21.pdf` | `9702_w98_ms_21.pdf` | 17 | 67 | 9 / 3 |

## How it relates to the doubt bank

The questions are the doubt-bank questions (same wording, same mark schemes), assembled into full-size papers in
syllabus order: Paper 1 keeps 40 of the 50 MCQs per subject, and the two Paper 2 sessions take every third written
question each (the last third is unused). **Do not index this set together with `doubt_bank`**: every question would
appear twice. Keep one of the two in `data/synthetic/`, or rename the other to start with a dot
(`.doubt_bank`), which `discover` ignores.

Ground truth (`ground_truth/<paper_id>.json`) has the same schema as the other sets, including `section` and `gap`
on every question. Page numbers were recorded while laying out the PDF; `verify` found no problems.

## What your v2 parsers do with this set

| finding | detail | fix |
|---|---|---|
| **a part's last answer line is deleted** | When the final answer line (dots plus "[3]") falls at the top of the next page, `clean` treats it as a running header: the same pattern repeats at the same height on several pages. The mark tag is lost and the question is skipped. 3 of 17 questions in `9700_s98_22` vanished. | exclude lines that are mostly dots or carry a mark tag from the running-header test |
| text lost at the end of a part | "NaOH(aq)." on its own line is removed as a figure label (seen in `9701_w98_21` 9(b)) | only treat short lines as figure labels inside a figure's bounding box |
| `answer = unit` lines | still end up in the part text | strip them in `clean.py` |
| the other findings | command words "Write" and "Deduce", chemistry ticks and Guidance, physics mark codes read as 0, MCQ not parsed | see the doubt bank README |

All other parts of the 17-question papers parsed with correct ids and marks.

## Use and regenerate

Put the folder at `data/synthetic/full_papers/`. To rebuild (needs `pip install reportlab`), copy the two files in
`generator/` into `tools/synthetic/` and run `python make_papers.py --out ../../data/synthetic/full_papers` from there.
`generator/bank_phys.py` also fixes one MCQ (physics question 11 of the bank) that said "the previous situation".
