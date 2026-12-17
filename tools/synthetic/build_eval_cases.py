#!/usr/bin/env python3
"""Turn the generated papers' ground truth into eval cases.

    python tools/synthetic/build_eval_cases.py [--set doubt_bank] [--out var/eval/cases]

Which set a case belongs to -- practice or held out -- comes from evals/split.json and
from the paper's own name, so a case cannot be moved between splits by rerunning this.
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "src"))

from biobot.config import get_settings            # noqa: E402
from biobot.evals.cases import build, load_split  # noqa: E402

def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--set", default="doubt_bank",
                        help="which folder under data/synthetic/ to read (default: doubt_bank)")
    parser.add_argument("--out", default=None, help="where to write the .jsonl files")
    args = parser.parse_args(argv)

    settings = get_settings()
    ground_truth = settings.synthetic_dir / args.set / "ground_truth"
    if not ground_truth.is_dir():
        print(f"no ground truth at {ground_truth}", file=sys.stderr)
        return 1
    out = Path(args.out) if args.out else settings.var_dir / "eval" / "cases"
    counts = build(ground_truth, out, load_split())
    for name, n in sorted(counts.items()):
        note = "  (never scored)" if name != "holdout" else ""
        print(f"{n:>5} cases -> {out / f'{name}.jsonl'}{note}")
    if "holdout" not in counts:
        print("warning: no held-out cases were produced, so there is nothing to score",
              file=sys.stderr)
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
