"""Read a run back: per subject, per syllabus section, and what changed since last time.

A before/after is the only thing that says whether a correction helped, and it is only
meaningful between two runs of the same split with the same embedding model -- change
either and the numbers are not comparable, so the comparison says so instead of
subtracting them anyway.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

@dataclass
class Row:
    name: str
    cases: int
    passed: int

    @property
    def share(self) -> float:
        return self.passed / self.cases if self.cases else 0.0

def load(path: Path) -> dict:
    return json.loads(Path(path).read_text(encoding="utf-8"))

def latest(var_dir: Path, split: str = "holdout", skip: int = 0) -> Path | None:
    runs = sorted((var_dir / "eval").glob(f"{split}-*.json"), reverse=True)
    return runs[skip] if len(runs) > skip else None

def rows(report: dict, key: str = "by_subject") -> list[Row]:
    return [Row(name, bucket["cases"], bucket["passed"])
            for name, bucket in report.get(key, {}).items()]

def table(report: dict, key: str = "by_subject") -> str:
    data = rows(report, key)
    if not data:
        return "(nothing to report)"
    width = max(len(r.name) for r in data)
    lines = [f"{'':<{width}}  cases  passed   %"]
    for row in data:
        lines.append(f"{row.name:<{width}}  {row.cases:>5}  {row.passed:>6}  {row.share:>5.0%}")
    total = Row("all", sum(r.cases for r in data), sum(r.passed for r in data))
    lines.append(f"{total.name:<{width}}  {total.cases:>5}  {total.passed:>6}  {total.share:>5.0%}")
    return "\n".join(lines)

def compare(current: dict, previous: dict) -> str:
    """What moved, and whether the two runs are comparable at all."""
    if current.get("split") != previous.get("split"):
        return (f"not comparable: this run is {current.get('split')} and the one before it "
                f"was {previous.get('split')}.")
    if current.get("embed_model") != previous.get("embed_model"):
        return ("not comparable: the embedding model changed "
                f"({previous.get('embed_model')} -> {current.get('embed_model')}), so the "
                "coverage thresholds changed with it. Re-measure them and run both again.")
    if not current.get("scored"):
        return "not a score: this was the practice split, which the tutor has already seen."

    before, after = previous.get("passed", 0), current.get("passed", 0)
    cases = current.get("cases", 0)
    if current.get("model") != previous.get("model"):
        note = f" (the model also changed: {previous.get('model')} -> {current.get('model')})"
    else:
        note = ""
    move = after - before
    direction = "up" if move > 0 else "down" if move < 0 else "unchanged"
    return (f"{after}/{cases} passed, {direction} {abs(move)} from {before}"
            f"/{previous.get('cases', 0)}{note}.")

def summarise(report: dict) -> str:
    header = (f"{report.get('split')} split, {report.get('cases')} cases, "
              f"{report.get('passed')} passed "
              f"({report.get('passed', 0) / max(1, report.get('cases', 1)):.0%}) "
              f"in {report.get('seconds')}s")
    if not report.get("scored"):
        header += "\nThis is the practice split. It is not a score: the tutor has seen these."
    parts = [header, "", "by subject", table(report, "by_subject"),
             "", "by kind", table(report, "by_kind")]
    sections = table(report, "by_section")
    if sections != "(nothing to report)":
        parts += ["", "by syllabus section", sections]
    if report.get("errors"):
        parts += ["", f"{len(report['errors'])} case(s) failed to run:"]
        parts += [f"  {e}" for e in report["errors"][:10]]
    return "\n".join(parts)
