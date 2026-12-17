"""Data contract shared by every pipeline stage.

extract -> clean -> segment -> link -> chunk all read and write these types,
so each stage can be tested on its own. Part's field names deliberately match
the synthetic ground truth (id, label_path, text, marks, command_word,
stem_chain, start_page, end_page), so tests compare the two directly.

An MCQ question is a Question with one Part: the Part carries the options and
the key. That way a multiple-choice question goes through the same link, chunk
and store code as a written part, with no second pipeline.
"""
from __future__ import annotations

import re
from dataclasses import asdict, dataclass, field
from enum import Enum
from typing import Any

# --------------------------------------------------------------------- enums

class Subject(str, Enum):
    """Values are the folder names under data/raw/ (config.SUBJECT_DIRS)."""
    BIOLOGY = "biology"
    CHEMISTRY = "chemistry"
    PHYSICS = "physics"

    @classmethod
    def from_syllabus(cls, syllabus: str) -> Subject | None:
        return _SYLLABUS_SUBJECT.get(syllabus)

    @property
    def syllabus(self) -> str:
        return _SUBJECT_SYLLABUS[self]

# Module level, not inside Subject: a dict assigned in an Enum body becomes a member.
_SYLLABUS_SUBJECT = {"9700": Subject.BIOLOGY, "9701": Subject.CHEMISTRY, "9702": Subject.PHYSICS}
_SUBJECT_SYLLABUS = {s: code for code, s in _SYLLABUS_SUBJECT.items()}

class PaperType(str, Enum):
    MCQ = "mcq"
    WRITTEN = "written"

    @classmethod
    def from_component(cls, component: str) -> PaperType | None:
        """AS Paper 1 (components 11-13) is multiple choice, Paper 2 (21-23) is written.
        Practical (3x) and A2 papers (4x, 5x) are not handled: None."""
        if len(component) != 2:
            return None
        return {"1": cls.MCQ, "2": cls.WRITTEN}.get(component[0])

class DocKind(str, Enum):
    """What a source file is."""
    QUESTION_PAPER = "qp"
    MARK_SCHEME = "ms"
    NOTES = "notes"

class ChunkKind(str, Enum):
    """What a stored chunk is. The retriever ranks corrections above everything else."""
    QUESTION_PAPER = "qp"
    NOTES = "notes"
    CORRECTION = "correction"
    EXEMPLAR = "exemplar"

class Coverage(str, Enum):
    """How well the papers cover a question. The retriever decides this before a single
    token is generated, and the tutor may not argue with it: STRONG answers in the
    scheme's words, WEAK answers only the overlap and says so, NONE refuses.

    The thresholds live in Settings, not here, because they belong to the embedding
    model -- change EMBED_MODEL and they have to be measured again."""
    STRONG = "strong"
    WEAK = "weak"
    NONE = "none"

    @property
    def label(self) -> str:
        return {"strong": "close match", "weak": "loose match", "none": "no match"}[self.value]

class MsFormat(str, Enum):
    """The four mark-scheme layouts. Values match the ground-truth 'format' strings."""
    BIO = "bio_semicolon"         # ';' ends a point, 'any n from:', A / I / R rulings
    CHEM = "chem_guidance"        # a tick per point, plus a Guidance column
    PHYS = "phys_marks_codes"     # the Marks column holds codes: C1, M1, A1, B1
    MCQ = "mcq_key_grid"          # Question / Key / Question / Keys

class FigureKind(str, Enum):
    VECTOR = "vector"   # drawn with lines and text: its labels are extractable text
    RASTER = "raster"   # an embedded image: nothing inside it can be read as text

# --------------------------------------------------------------------- codes

SERIES = {"m": "Feb/Mar", "s": "May/Jun", "w": "Oct/Nov"}
_CODE = re.compile(r"^(?P<syl>\d{4})_(?P<ser>[msw])(?P<yy>\d{2})_(?P<kind>qp|ms)_(?P<comp>\d{1,2})$")
_BANK = re.compile(r"^(?P<syl>\d{4})_dt_(?P<type>mcq|written)_(?P<set>\d{2})_(?P<kind>qp|ms)$")

@dataclass(frozen=True)
class PaperCode:
    """Cambridge file stem, e.g. 9700_s22_qp_22."""
    syllabus: str
    series: str       # m / s / w
    year: int         # 2022
    kind: DocKind     # qp / ms
    component: str    # "22"

    @classmethod
    def parse(cls, stem: str) -> PaperCode | None:
        m = _CODE.match(stem.lower())
        if not m:
            return None
        return cls(m["syl"], m["ser"], 2000 + int(m["yy"]), DocKind(m["kind"]), m["comp"])

    @property
    def subject(self) -> Subject | None:
        return Subject.from_syllabus(self.syllabus)

    @property
    def paper_type(self) -> PaperType | None:
        return PaperType.from_component(self.component)

    @property
    def pair_key(self) -> str:
        """Same for a question paper and its mark scheme: 9700_s22_22."""
        return f"{self.syllabus}_{self.series}{self.year % 100:02d}_{self.component}"

    @property
    def stem(self) -> str:
        return f"{self.syllabus}_{self.series}{self.year % 100:02d}_{self.kind.value}_{self.component}"

    @property
    def label(self) -> str:
        """Human citation: 9700/22/M/J/22."""
        s = {"m": "F/M", "s": "M/J", "w": "O/N"}[self.series]
        return f"{self.syllabus}/{self.component}/{s}/{self.year % 100:02d}"

@dataclass(frozen=True)
class BankCode:
    """File stem of a generated doubt-topic paper, e.g. 9702_dt_mcq_01_qp."""
    syllabus: str
    paper_type: PaperType
    set_no: int
    kind: DocKind

    @classmethod
    def parse(cls, stem: str) -> BankCode | None:
        m = _BANK.match(stem.lower())
        if not m:
            return None
        return cls(m["syl"], PaperType(m["type"]), int(m["set"]), DocKind(m["kind"]))

    @property
    def subject(self) -> Subject | None:
        return Subject.from_syllabus(self.syllabus)

    @property
    def pair_key(self) -> str:
        return f"{self.syllabus}_dt_{self.paper_type.value}_{self.set_no:02d}"

    @property
    def stem(self) -> str:
        return f"{self.pair_key}_{self.kind.value}"

    @property
    def label(self) -> str:
        return f"{self.syllabus} doubt-topic bank, {self.paper_type.value} set {self.set_no:02d}"

AnyCode = PaperCode | BankCode

def parse_code(stem: str) -> AnyCode | None:
    """A Cambridge stem, a doubt-bank stem, or None (notes, compilations, anything else)."""
    return PaperCode.parse(stem) or BankCode.parse(stem)

# ------------------------------------------------------------- command words

# Cambridge command words, plus ones the 9700 / 9701 / 9702 papers use in practice.
COMMAND_WORDS = frozenset("""
account analyse assess calculate comment compare complete consider contrast
deduce define demonstrate derive describe determine develop discuss distinguish
draw estimate evaluate examine explain find give identify justify label list
name outline plot predict show sketch state suggest summarise use write
""".split())

# Split only before a capital, so "Fig. 1.1" and "e.g. the" don't end a sentence.
_SENTENCE = re.compile(r"(?<=[.?!])\s+(?=[A-Z(])")
# Lead-ins can follow a figure caption mid-sentence: "... Fig. 2.2 With reference to Fig. 2.2, state ..."
_LEAD_IN = re.compile(r"\b(?:with reference to|referring to|using)\b[^,]{0,60},\s*([A-Za-z]+)", re.I)
_WORD = re.compile(r"[A-Za-z]+")

def _cmd(word: str) -> str | None:
    w = word.strip(",;:.").lower()
    return w.capitalize() if w in COMMAND_WORDS else None

def detect_command_word(text: str) -> str | None:
    """The command word of a part, tried in order of reliability:
    1. first word of a sentence               'Explain why ...'
    2. first word after a short opening clause 'In the space below, draw ...'
    3. after a lead-in anywhere                '... Fig. 2.2 With reference to Fig. 2.2, state ...'
    4. any capitalised command word            '... palmitate oleate Outline the features ...'
    """
    sentences = [s for s in _SENTENCE.split(text.strip()) if s.split()]
    for s in sentences:
        if (c := _cmd(s.split()[0])):
            return c
        head, comma, tail = s.partition(",")
        if comma and len(head.split()) <= 10 and tail.split() and (c := _cmd(tail.split()[0])):
            return c
    for lead in _LEAD_IN.finditer(text):
        if (c := _cmd(lead[1])):
            return c
    for w in _WORD.findall(text):
        if w[0].isupper() and (c := _cmd(w)):
            return c
    return None

# ------------------------------------------------------------------ part ids

_PART_ID = re.compile(r"^(\d+)((?:\([a-z]+\))*)$")
_MARK_CODE = re.compile(r"^([BMAC])(\d)$")

def make_part_id(question: int, label_path: tuple[str, ...] | list[str]) -> str:
    return f"{question}" + "".join(f"({p})" for p in label_path)

def parse_part_id(part_id: str) -> tuple[int, tuple[str, ...]]:
    """'3(b)(ii)' -> (3, ('b', 'ii')); an MCQ id '7' -> (7, ())"""
    m = _PART_ID.match(part_id.replace(" ", ""))
    if not m:
        raise ValueError(f"not a part id: {part_id!r}")
    return int(m[1]), tuple(re.findall(r"\(([a-z]+)\)", m[2]))

def marks_from_codes(codes: list[str]) -> int:
    """Physics mark codes: B / M / A / C followed by how many marks. ['C1', 'A1'] -> 2."""
    total = 0
    for code in codes:
        m = _MARK_CODE.match(code)
        if not m:
            raise ValueError(f"not a mark code: {code!r}")
        total += int(m[2])
    return total

# -------------------------------------------------------------------- models

@dataclass
class MarkPoint:
    """One creditable point from a mark scheme row (text up to its ';' or its tick)."""
    text: str
    alternatives: list[str] = field(default_factory=list)  # 'A ...' lines: also accept
    notes: list[str] = field(default_factory=list)         # 'I'/'R'/'AW' rulings, 'e.g.' examples

@dataclass
class FigureRef:
    """Where a figure is in the paper and, once cropped, where its image is stored."""
    label: str                                   # "Fig. 3.1"
    page: int
    kind: FigureKind = FigureKind.VECTOR
    bbox: list[float] | None = None              # x0, y0, x1, y1 in PDF points
    image: str | None = None                     # cropped PNG, relative to data/figures

@dataclass
class Part:
    """A leaf part: the thing that carries marks. For an MCQ it is the whole question."""
    id: str                            # "3(b)(ii)"; an MCQ is just "7"
    label_path: list[str]              # ["b", "ii"]; [] for unlabelled single-part questions and MCQs
    text: str
    marks: int
    command_word: str | None
    stem_chain: list[str]              # question stem, then group text for (i)/(ii)
    start_page: int
    end_page: int
    mark_points: list[MarkPoint] = field(default_factory=list)
    ms_text: str | None = None         # the mark scheme's answer cell, verbatim
    ms_guidance: str | None = None     # Guidance column (chemistry) / part-level notes
    ms_codes: list[str] = field(default_factory=list)   # physics: ["C1", "A1"], one per mark
    options: dict[str, str] = field(default_factory=dict)  # MCQ: {"A": "...", ..., "D": "..."}
    key: str | None = None             # MCQ: the correct letter, filled in when the mark scheme is linked

    def __post_init__(self) -> None:
        if self.marks < 0:
            raise ValueError(f"{self.id}: marks must be >= 0, got {self.marks}")
        if self.key is not None and self.options and self.key not in self.options:
            raise ValueError(f"{self.id}: key {self.key!r} is not one of {sorted(self.options)}")

@dataclass
class Question:
    number: int
    stem: str
    parts: list[Part]
    start_page: int
    end_page: int
    tables: list[list[list[str]]] = field(default_factory=list)
    ref: str | None = None             # source tag in compilations, e.g. "9700/22/F/M/17 Q4"
    figures: list[FigureRef] = field(default_factory=list)
    section: str | None = None         # syllabus section such as "10.1-10.3", when known

    @property
    def total_marks(self) -> int:
        return sum(p.marks for p in self.parts)

@dataclass
class Paper:
    source: str                        # file name
    kind: DocKind
    code: AnyCode | None               # None for notes / non-Cambridge names
    page_count: int
    questions: list[Question] = field(default_factory=list)
    subject: Subject | None = None     # from the code when it has one, else from the folder
    paper_type: PaperType | None = None
    synthetic: bool = False            # generated practice paper, never real Cambridge text

    def __post_init__(self) -> None:
        if self.code is not None:
            self.subject = self.subject or self.code.subject
            self.paper_type = self.paper_type or self.code.paper_type

    @property
    def paper_id(self) -> str:
        return self.code.stem if self.code else self.source.rsplit(".", 1)[0]

    @property
    def label(self) -> str:
        """What to cite to the student: 9700/22/M/J/22."""
        return self.code.label if self.code else self.paper_id

    def parts(self) -> list[Part]:
        return [p for q in self.questions for p in q.parts]

    def to_dict(self) -> dict[str, Any]:
        d = asdict(self)
        d["kind"] = self.kind.value
        d["code"] = self.code.stem if self.code else None
        d["subject"] = self.subject.value if self.subject else None
        d["paper_type"] = self.paper_type.value if self.paper_type else None
        for q in d["questions"]:
            for f in q["figures"]:
                f["kind"] = f["kind"].value
        return d

    @classmethod
    def from_dict(cls, d: dict[str, Any]) -> Paper:
        qs = []
        for q in d.get("questions", []):
            parts = [Part(**{**p, "mark_points": [MarkPoint(**mp) for mp in p.get("mark_points", [])]})
                     for p in q["parts"]]
            figs = [FigureRef(**{**f, "kind": FigureKind(f["kind"])}) for f in q.get("figures", [])]
            qs.append(Question(q["number"], q["stem"], parts, q["start_page"], q["end_page"],
                               q.get("tables", []), q.get("ref"), figs, q.get("section")))
        return cls(d["source"], DocKind(d["kind"]),
                   parse_code(d["code"]) if d.get("code") else None, d["page_count"], qs,
                   Subject(d["subject"]) if d.get("subject") else None,
                   PaperType(d["paper_type"]) if d.get("paper_type") else None,
                   d.get("synthetic", False))

@dataclass
class MarkRow:
    """One row of a mark scheme, whichever of the four layouts it came from."""
    id: str                                                  # "3(b)(ii)" or an MCQ number "7"
    marks: int
    answer_lines: list[str] = field(default_factory=list)    # the answer cell, line by line, verbatim
    points: list[MarkPoint] = field(default_factory=list)
    guidance: list[str] = field(default_factory=list)        # Guidance column / rulings for the whole part
    codes: list[str] = field(default_factory=list)           # physics: ["C1", "A1"]
    key: str | None = None                                   # MCQ: "A" to "D"

@dataclass
class MarkScheme:
    source: str
    code: AnyCode | None
    format: MsFormat
    page_count: int
    rows: dict[str, MarkRow] = field(default_factory=dict)   # keyed by MarkRow.id
    warnings: list[str] = field(default_factory=list)        # what the parser could not read

    @property
    def pair_key(self) -> str | None:
        return self.code.pair_key if self.code else None

    @property
    def total_marks(self) -> int:
        return sum(r.marks for r in self.rows.values())

# Chroma metadata values must be str, int, float or bool: no None, no lists.
Scalar = str | int | float | bool

@dataclass
class Chunk:
    id: str             # stable, e.g. "9700_s22_qp_22:3(b)(ii)"; makes upserts idempotent
    text: str           # full text shown to the LLM (stem + part + marks + mark points)
    search_text: str    # short text that gets embedded (stays under the model's input limit)
    metadata: dict[str, Scalar] = field(default_factory=dict)

    @staticmethod
    def clean_metadata(raw: dict[str, Any]) -> dict[str, Scalar]:
        out: dict[str, Scalar] = {}
        for k, v in raw.items():
            if v is None:
                continue
            if isinstance(v, (list, tuple)):
                v = " | ".join(map(str, v))
            elif isinstance(v, Enum):
                v = v.value
            elif not isinstance(v, (str, int, float, bool)):
                v = str(v)
            out[k] = v
        return out
