"""Run the cases. Score only the ones that were held out.

What each kind of case passes on:

    mcq          predicted key == scheme key. By code, not by reading the explanation.
    calculation  the value within the rounding rule, and the unit. A right number with
                 the wrong unit fails; the model does not mark its own arithmetic.
    written      mark points found in the answer. The rule below is deliberately plain
                 and deliberately visible: a point counts when enough of its content
                 words appear. It is reported as points matched out of points available,
                 never dressed up as a mark -- a hidden fuzzy score called "the mark" is
                 worse than no score at all.

A run over the practice split is allowed and is recorded as scored=False. It is for
looking at while developing; reporting it as progress is the thing this guards against.
"""
from __future__ import annotations

import json
import re
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

from ..config import Settings, get_settings
from ..models import Subject
from .cases import Case, load_cases

# A number is right if it is within this fraction, which covers the rounding an examiner
# allows ('allow 6.7% to 7%') without passing an answer that is simply wrong.
_TOLERANCE = 0.02
_KEY = re.compile(r"\b(?:answer|key)\s*(?:is|:|=)?\s*\(?([A-D])\)?\b", re.IGNORECASE)
_LONE_KEY = re.compile(r"^\s*\(?([A-D])\)?[\s.)]*$", re.MULTILINE)
_NUMBER = re.compile(r"[-+]?\d+(?:\.\d+)?(?:\s*[eE×x*]\s*10?\s*[⁻-]?\d+)?")
_WORD = re.compile(r"[a-zÀ-ɏ]{4,}")
# Words that match everywhere and so prove nothing about a mark point.
_STOP = frozenset("""that this with from have been they their there which when where about
into than then them your because while would could should these those more most some such
other another through during before after above below between both each very also only""".split())

@dataclass
class CaseResult:
    id: str
    kind: str
    subject: str
    section: str | None
    passed: bool
    detail: str = ""
    coverage: str = ""
    points_matched: int = 0
    points_available: int = 0

@dataclass
class EvalReport:
    split: str
    scored: bool
    model: str
    embed_model: str
    started: float = field(default_factory=time.time)
    results: list[CaseResult] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    @property
    def cases(self) -> int:
        return len(self.results)

    @property
    def passed(self) -> int:
        return sum(1 for r in self.results if r.passed)

    def to_dict(self) -> dict:
        return {
            "split": self.split, "scored": self.scored, "model": self.model,
            "embed_model": self.embed_model, "cases": self.cases, "passed": self.passed,
            "seconds": round(time.time() - self.started, 1),
            "by_subject": self._group(lambda r: r.subject),
            "by_section": self._group(lambda r: f"{r.subject}/{r.section or '-'}"),
            "by_kind": self._group(lambda r: r.kind),
            "results": [asdict(r) for r in self.results],
            "errors": self.errors,
        }

    def _group(self, key) -> dict[str, dict[str, int]]:
        out: dict[str, dict[str, int]] = {}
        for result in self.results:
            bucket = out.setdefault(key(result), {"cases": 0, "passed": 0})
            bucket["cases"] += 1
            bucket["passed"] += int(result.passed)
        return dict(sorted(out.items()))

def predicted_key(answer: str) -> str | None:
    """The letter the tutor actually gave. The explanation is not consulted."""
    if (m := _KEY.search(answer)):
        return m[1].upper()
    if (m := _LONE_KEY.search(answer)):
        return m[1].upper()
    return None

def _numbers(text: str) -> list[float]:
    out = []
    for raw in _NUMBER.findall(text):
        cleaned = re.sub(r"\s*[×x*]\s*10\s*", "e", raw).replace("⁻", "-")
        cleaned = re.sub(r"\s+", "", cleaned)
        try:
            out.append(float(cleaned))
        except ValueError:
            continue
    return out

def check_calculation(case: Case, answer: str) -> tuple[bool, str]:
    if case.value is None:
        return False, "the case has no expected value"
    found = _numbers(answer)
    close = [n for n in found
             if abs(n - case.value) <= max(abs(case.value) * _TOLERANCE, 1e-12)]
    if not close:
        return False, f"expected {case.value:g}, the answer gave {found[:4] or 'no number'}"
    if case.unit:
        # The unit is part of the answer. Compared without spaces, because 'm s-2' and
        # 'ms-2' are the same unit written two ways.
        flat = re.sub(r"\s+", "", answer.lower())
        if re.sub(r"\s+", "", case.unit.lower()) not in flat:
            return False, f"the number is right but the unit {case.unit!r} is missing"
    return True, f"{case.value:g} {case.unit or ''}".strip()

def content_words(text: str) -> set[str]:
    return {w for w in _WORD.findall(text.lower()) if w not in _STOP}

def match_points(case: Case, answer: str) -> tuple[int, int]:
    """How many mark points the answer actually contains.

    A point counts when at least two thirds of its content words appear in the answer.
    That is a blunt rule and it is meant to be visible: it does not understand synonyms,
    so it under-counts a correct answer written in other words. It is reported as points
    matched, never as a mark.
    """
    answer_words = content_words(answer)
    matched = 0
    for point in case.points:
        words = content_words(point)
        if not words:
            continue
        if len(words & answer_words) / len(words) >= 2 / 3:
            matched += 1
    return matched, len([p for p in case.points if content_words(p)])

def score_case(case: Case, answer: str, coverage: str) -> CaseResult:
    result = CaseResult(id=case.id, kind=case.kind, subject=case.subject,
                        section=case.section, passed=False, coverage=coverage)
    if case.kind == "mcq":
        got = predicted_key(answer)
        result.passed = got == case.key
        result.detail = f"gave {got or 'no letter'}, scheme says {case.key}"
    elif case.kind == "calculation":
        result.passed, result.detail = check_calculation(case, answer)
    else:
        matched, available = match_points(case, answer)
        result.points_matched, result.points_available = matched, available
        # Every point found is the only honest pass condition for a rule this blunt.
        result.passed = available > 0 and matched == available
        result.detail = f"{matched}/{available} mark points found"
    return result

def run_eval(settings: Settings | None = None, repo=None, store=None, embedder=None,
             split: str = "holdout", tutor=None, limit: int | None = None,
             on_case=None) -> EvalReport:
    """Run one split end to end. Needs Ollama: every case is a real answer."""
    settings = settings or get_settings()
    cases_dir = settings.var_dir / "eval" / "cases"
    cases = load_cases(cases_dir / f"{split}.jsonl")
    report = EvalReport(split=split, scored=(split == "holdout"),
                        model=settings.ollama_model, embed_model=settings.embed_model)
    if not cases:
        report.errors.append(
            f"no cases in {cases_dir / f'{split}.jsonl'}. Build them first: "
            "`python tools/synthetic/build_eval_cases.py`")
        return report

    if tutor is None:
        from ..retrieve.retriever import Retriever
        from ..tutor.agent import Tutor
        from ..tutor.llm import get_llm
        from ..index.embed import get_embedder
        from ..index.store import get_store
        store = store or get_store(settings)
        embedder = embedder or get_embedder(settings.embed_model)
        tutor = Tutor(Retriever(store, embedder, settings), get_llm(settings), settings)

    for i, case in enumerate(cases[:limit] if limit else cases):
        try:
            answer = tutor.ask(case.question, Subject(case.subject))
            result = score_case(case, answer.text, answer.coverage.value)
        except Exception as e:
            result = CaseResult(id=case.id, kind=case.kind, subject=case.subject,
                                section=case.section, passed=False,
                                detail=f"{type(e).__name__}: {e}")
            report.errors.append(f"{case.id}: {e}")
        report.results.append(result)
        if on_case:
            on_case(i + 1, len(cases), result)

    if repo is not None:
        repo.add_eval_run(split=split, model=report.model, embed_model=report.embed_model,
                          cases=report.cases, passed=report.passed,
                          report=report.to_dict(), scored=report.scored)
    _write(report, settings)
    return report

def _write(report: EvalReport, settings: Settings) -> Path:
    out = settings.var_dir / "eval"
    out.mkdir(parents=True, exist_ok=True)
    target = out / f"{report.split}-{time.strftime('%Y%m%d-%H%M%S')}.json"
    target.write_text(json.dumps(report.to_dict(), indent=1, ensure_ascii=False), encoding="utf-8")
    return target
