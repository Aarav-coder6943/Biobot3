"""Build full-length mock AS papers from the doubt-bank questions: per subject one 40-question
Paper 1 (MCQ) and two Paper 2 sessions (structured), each with a mark scheme PDF and ground truth.

    python make_papers.py [--out DIR]

Files are named like Cambridge ones with year 98 (9700_s98_qp_22.pdf) and every page says
SYNTHETIC FIXTURE, so none can be mistaken for a real paper. The questions are the doubt-bank
ones, so do not index this set together with doubt_bank: the same questions would appear twice.
"""
import argparse
import json
from pathlib import Path

from reportlab.platypus import PageBreak, Paragraph, Spacer

import content as ct
import make_bank as mb
import make_fixtures as mf

S = mf.S
YEAR = "98"
SESSION = {"s": ("May/June", "M/J"), "w": ("October/November", "O/N")}
PAPER = {"mcq": ("Paper 1 Multiple Choice", "1 hour"), "written": ("Paper 2 AS Level Structured Questions", "1 hour 15 minutes")}
CUR2 = {}


def cover(meta, kind, total, instructions):
    items = [Spacer(1, 40), Paragraph(f"AS LEVEL {meta['name']}", S["title"]), Spacer(1, 8),
             Paragraph(f"{CUR2['code']}/{CUR2['comp']}", S["sub"]), Paragraph(CUR2["paper"], S["sub"]),
             Paragraph(CUR2["session"], S["sub"]), Paragraph(CUR2["time"], S["sub"]), Spacer(1, 22),
             Paragraph("<b>INSTRUCTIONS</b>", S["body"]), Paragraph(instructions, S["body"]), Spacer(1, 8),
             Paragraph("<b>INFORMATION</b>", S["body"]),
             Paragraph(f"The total mark for this paper is {total}.", S["body"])]
    if meta["data_table"]:
        items += [Spacer(1, 12), Paragraph("<b>DATA</b>", S["body"]), Spacer(1, 4), mf.data_table(meta["data_table"])]
    return items + [Spacer(1, 24), Paragraph(mf.DISCLAIMER, S["sub"]), PageBreak()]


def written_cover(meta, code, comp, total):
    return cover(meta, "", total, "Answer <b>all</b> questions. Write your answer to each question in the space provided. "
                 "Do not use an erasable pen or correction fluid. The number of marks for each question or part "
                 "question is shown in brackets [ ].")


def ms_cover(meta, code, comp, total, title2):
    return [Spacer(1, 20), Paragraph(f"AS LEVEL {meta['name']}", S["title"]), Spacer(1, 6),
            Paragraph(f"{CUR2['code']}/{CUR2['comp']}", S["sub"]), Paragraph(CUR2["paper"], S["sub"]),
            Paragraph(f"{CUR2['session']} - MARK SCHEME", S["sub"]), Paragraph(f"Maximum Mark: {total}", S["sub"]),
            Paragraph(mf.DISCLAIMER, S["sub"]), Spacer(1, 18)]


mb.cover, mf.written_cover, mf.ms_cover, mb.ms_cover = cover, written_cover, ms_cover, ms_cover


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default="biobot3_full_papers")
    out = Path(ap.parse_args().out)
    (out / "pdfs").mkdir(parents=True, exist_ok=True)
    (out / "ground_truth").mkdir(exist_ok=True)
    manifest, problems = [], []

    for code, sj in mb.SUBJECTS.items():
        bank, titles = sj["bank"], dict(sj["bank"].SECTIONS)
        meta = dict(name=sj["name"], data_table=getattr(bank, "DATA", None), ms_format=sj["ms_format"], ms_columns=sj["ms_columns"])
        mcq = [q for i, q in enumerate(ct.balance_keys(bank.MCQ)) if i % 5 != 4]       # 50 -> 40, still in syllabus order
        specs = [("mcq", "s", "12", mcq), ("written", "s", "22", bank.W[0::3]), ("written", "w", "21", bank.W[1::3])]
        for ptype, ser, comp, raw in specs:
            pair = f"{code}_{ser}{YEAR}_{comp}"
            qp_name, ms_name = f"{code}_{ser}{YEAR}_qp_{comp}.pdf", f"{code}_{ser}{YEAR}_ms_{comp}.pdf"
            qp_path, ms_path = out / "pdfs" / qp_name, out / "pdfs" / ms_name
            items = mb.prep(raw, titles)
            CUR2.update(code=code, comp=comp, paper=PAPER[ptype][0], time=PAPER[ptype][1],
                        session=f"{SESSION[ser][0]} 20{YEAR}")
            header = f"{code}/{comp}/{SESSION[ser][1]}/{YEAR}"
            qp_store, ms_store = {}, {}
            if ptype == "written":
                m = dict(meta, written=items)
                flat = [dict(id=f"{n}" + "".join(f"({p})" for p in lp), leaf=leaf)
                        for n, q in enumerate(items, 1) for lp, leaf, _ in mf.leaf_ids(n, q["parts"])]
                total = sum(i["leaf"]["marks"] for i in flat)
                rec, pages = mf.build(qp_path, header, mf.written_story_fn(m, code, comp, total, qp_store), pair)
                for q, src in zip(qp_store["questions"], items):
                    q["start_page"], q["end_page"] = rec[f"q{q['number']}:start"], rec[f"q{q['number']}:end"]
                    q["section"], q["topic"], q["gap"] = src["sec"], src["sec_title"], src["gap"]
                    if q["figure"]:
                        q["figure"]["page"] = rec["fig:" + src["fig"]["label"]]
                    for it in q["items"]:
                        it["start_page"], it["end_page"] = rec[it["id"] + ":start"], rec[it["id"] + ":end"]
                _, ms_pages = mf.build(ms_path, header, mf.written_ms_story(m, code, comp, total, flat, ms_store), pair + " mark scheme", turn_over=False)
                qp_gt = {"file": qp_name, "page_count": pages, "total_marks": total, "questions": qp_store["questions"]}
                ms_gt = {"file": ms_name, "page_count": ms_pages, "format": sj["ms_format"], "columns": sj["ms_columns"], "total_marks": total, "rows": ms_store["rows"]}
            else:
                total = len(items)
                rec, pages = mf.build(qp_path, header, mb.mcq_story_fn(meta, items, qp_store), pair)
                for q in qp_store["questions"]:
                    q["start_page"] = rec[f"q{q['number']}:start"]
                    if q["figure"]:
                        q["figure"]["page"] = rec["fig:" + q["figure"]["label"]]
                _, ms_pages = mf.build(ms_path, header, mb.mcq_ms_story_fn(meta, items, ms_store), pair + " mark scheme", turn_over=False)
                qp_gt = {"file": qp_name, "page_count": pages, "total_marks": total, "questions": qp_store["questions"]}
                ms_gt = {"file": ms_name, "page_count": ms_pages, "format": "mcq_key_grid", "columns": ["Question", "Key", "Question", "Key"], "total_marks": total, "keys": ms_store["keys"]}
            gt = {"paper_id": pair, "synthetic": True, "subject": sj["subject"], "syllabus": code, "component": comp,
                  "paper_type": ptype, "series": ser, "year": 2000 + int(YEAR), "question_paper": qp_gt, "mark_scheme": ms_gt,
                  "noise_strings": [mf.DISCLAIMER, header, "[Turn over", "<page number>"] + (["[Total: n]", "answer = ........"] if ptype == "written" else [])}
            pr = mf.verify(gt, qp_path, ms_path)
            problems += [f"{pair}: {p}" for p in pr]
            (out / "ground_truth" / f"{pair}.json").write_text(json.dumps(gt, indent=2, ensure_ascii=False))
            manifest.append({"paper_id": pair, "subject": sj["subject"], "paper_type": ptype, "qp_file": qp_name, "ms_file": ms_name,
                             "qp_pages": pages, "ms_pages": ms_pages, "total_marks": total, "questions": len(qp_gt["questions"]),
                             "ms_format": ms_gt["format"], "sections": sorted({q["section"] for q in qp_gt["questions"]})})
            print(f"{pair:<14} {ptype:<8} qp {pages:>2}p ms {ms_pages}p  {total:>3} marks  {len(qp_gt['questions']):>2} questions  {len(pr)} problems")
    (out / "manifest.json").write_text(json.dumps(manifest, indent=2, ensure_ascii=False))
    print("\nverify problems:", len(problems))
    for p in problems[:20]:
        print("  -", p)


if __name__ == "__main__":
    main()
