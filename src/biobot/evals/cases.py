"""Turn the generated papers' ground truth into eval cases, and keep the split honest.

Three kinds of case, because three different things can be checked by code:

    mcq          the predicted key letter equals the scheme's key. Nothing else is a
                 pass. A fluent explanation with the wrong letter is a failed answer.
    calculation  the number and the unit, checked the way calc.py computes them. A
                 right number with the wrong unit fails.
    written      matched against the mark points. The rule for what counts as matched is
                 in run.py, and until it is a rule worth defending it reports unmatched
                 points instead of a percentage -- a hidden fuzzy score called "the mark"
                 is worse than no score.

Which set a case came from travels with it, so a run cannot quietly include a practice
paper in a reported score.
"""
from __future__ import annotations

import json
import re
from dataclasses import asdict, dataclass, field
from pathlib import Path

SPLIT_FILE = Path(__file__).parent / "split.json"
_BANK = re.compile(r"^(?P<syl>\d{4})_dt_(?P<type>mcq|written)_(?P<set>\d{2})$")
# 'answer = ....... m s-2' gives the unit the scheme expects back.
_UNIT = re.compile(r"answer\s*=\s*[.…\s]*(.+)$", re.IGNORECASE)
_NUMBER = re.compile(r"[-+]?\d*\.?\d+(?:\s*[×x*]\s*10[⁻-]?[⁰-⁹\d]+)?")

@dataclass
class Case:
    id: str
    kind: str                     # mcq / calculation / written
    subject: str
    question: str
    paper_id: str
    part_id: str
    split: str                    # practice / holdout / unassigned
    section: str | None = None
    key: str | None = None        # mcq
    value: float | None = None    # calculation
    unit: str | None = None
    marks: int = 1
    points: list[str] = field(default_factory=list)

    def to_json(self) -> str:
        return json.dumps(asdict(self), ensure_ascii=False)

def load_split(path: Path | None = None) -> dict:
    return json.loads((path or SPLIT_FILE).read_text(encoding="utf-8"))

def split_of(paper_id: str, split: dict) -> str:
    """practice, holdout, or unassigned -- from the generated paper's own name."""
    m = _BANK.match(paper_id)
    if not m:
        return "unassigned"
    key = "mcq_sets" if m["type"] == "mcq" else "written_sets"
    number = int(m["set"])
    for name in ("practice", "holdout"):
        if number in split.get(name, {}).get(key, []):
            return name
    return "unassigned"

def _calculation(item: dict, row: dict | None) -> tuple[float | None, str | None]:
    """A calculation case needs a number and a unit that code can check."""
    answer_line = item.get("answer_line") or ""
    unit = None
    if (m := _UNIT.search(answer_line)):
        unit = m[1].strip() or None
    value = None
    for line in reversed((row or {}).get("answer_lines", [])):
        numbers = _NUMBER.findall(line)
        if numbers:
            try:
                value = float(re.sub(r"[×x*]\s*10", "e", numbers[-1]).replace(" ", "")
                              .replace("⁻", "-"))
            except ValueError:
                value = None
            break
    return value, unit

def from_ground_truth(path: Path, split: dict) -> list[Case]:
    data = json.loads(path.read_text(encoding="utf-8"))
    paper_id = data["paper_id"]
    where = split_of(paper_id, split)
    subject = data["subject"]
    scheme = data["mark_scheme"]
    cases: list[Case] = []

    if data["paper_type"] == "mcq":
        keys = scheme.get("keys", {})
        for question in data["question_paper"]["questions"]:
            number = str(question["number"])
            key = keys.get(number) or question.get("key")
            if not key:
                continue
            options = "\n".join(f"{k} {v}" for k, v in sorted(question["options"].items()))
            cases.append(Case(
                id=f"{paper_id}:{number}", kind="mcq", subject=subject,
                question=f"{question['stem']}\n{options}", paper_id=paper_id,
                part_id=number, split=where, section=question.get("section"), key=key))
        return cases

    rows = {r["id"]: r for r in scheme.get("rows", [])}
    for question in data["question_paper"]["questions"]:
        for item in question.get("items", []):
            row = rows.get(item["id"])
            points = [p.strip(" ;✓") for p in (row or {}).get("answer_lines", [])
                      if p.strip(" ;✓")]
            value, unit = _calculation(item, row)
            kind = "calculation" if (item.get("command_word") == "Calculate"
                                     and value is not None) else "written"
            text = " ".join([*item.get("stem_chain", []), item["text"]]).strip()
            cases.append(Case(
                id=f"{paper_id}:{item['id']}", kind=kind, subject=subject, question=text,
                paper_id=paper_id, part_id=item["id"], split=where,
                section=question.get("section"), value=value, unit=unit,
                marks=item.get("marks", 1), points=points))
    return cases

def build(ground_truth_dir: Path, out_dir: Path, split: dict | None = None) -> dict[str, int]:
    """Write eval/cases/<split>.jsonl from a set's ground truth."""
    split = split or load_split()
    out_dir.mkdir(parents=True, exist_ok=True)
    buckets: dict[str, list[Case]] = {}
    for path in sorted(ground_truth_dir.glob("*.json")):
        for case in from_ground_truth(path, split):
            buckets.setdefault(case.split, []).append(case)
    counts = {}
    for name, cases in buckets.items():
        target = out_dir / f"{name}.jsonl"
        target.write_text("\n".join(c.to_json() for c in cases) + "\n", encoding="utf-8")
        counts[name] = len(cases)
    return counts

def load_cases(path: Path) -> list[Case]:
    if not path.is_file():
        return []
    return [Case(**json.loads(line)) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]
