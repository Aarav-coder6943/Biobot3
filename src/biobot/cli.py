"""The `biobot` command.

    biobot init             make the data folders
    biobot config           print every setting as it actually resolved
    biobot ingest [--reset] read the PDFs and index them
    biobot ask [--subject]  ask one question, or start a conversation
    biobot serve            run the local web app
    biobot eval             score the held-out papers

Every heavy import -- torch, Chroma, FastAPI -- happens inside the command that needs
it, so `biobot --help` and `biobot config` stay instant and still work on a machine
where the model has never been downloaded.
"""
from __future__ import annotations

import argparse
import sys
from dataclasses import fields
from pathlib import Path

from . import __version__
from .config import Settings, get_settings

def _show(value: object, root: Path) -> str:
    """Paths under the project root are shown relative to it, so the output stays readable."""
    if isinstance(value, Path) and value != root:
        try:
            return str(value.relative_to(root))
        except ValueError:
            pass
    return str(value)

def _init(settings: Settings, args) -> int:
    missing = [d for d in settings.dirs if not d.is_dir()]
    settings.ensure_dirs()
    for d in settings.dirs:
        print(f"{'created' if d in missing else 'ok     '}  {_show(d, settings.root)}")
    print(f"\n{len(missing)} created, {len(settings.dirs) - len(missing)} already there, "
          f"under {settings.root}")
    print("Next: put your papers in data/raw/<subject>/, named as Cambridge names them.")
    return 0

def _config(settings: Settings, args) -> int:
    width = max(len(f.name) for f in fields(settings))
    for f in fields(settings):
        print(f"{f.name:<{width}}  {_show(getattr(settings, f.name), settings.root)}")
    return 0

# --------------------------------------------------------------------- ingest

def _ingest(settings: Settings, args) -> int:
    from .index.embed import get_embedder
    from .index.store import ModelMismatchError, get_store
    from .ingest.pipeline import run

    store = get_store(settings)
    embedder = get_embedder(settings.embed_model)
    if args.reset:
        # Explicit, never quiet: a reset drops the collection, and the approved
        # corrections living in it go with it, so they are put back afterwards.
        print(f"Dropping the collection {settings.collection!r} and rebuilding it.")
        store.reset()

    try:
        report = run(settings, store=store, embed=embedder.embed,
                     count=embedder.count_tokens, only=args.only)
    except ModelMismatchError as e:
        print(f"biobot: {e}", file=sys.stderr)
        return 2

    for warning in report.warnings:
        print(f"  ! {warning}")
    for result in report.files:
        mark = "ok " if result.ok else "FAIL"
        print(f"{mark} {result.source:<32} {result.parts:>4} part(s), "
              f"{len(result.chunks):>4} chunk(s)")
        for warning in result.warnings:
            print(f"      ! {warning}")
        if result.error:
            print(f"      ERROR {result.error}")
    for paper_id in report.removed:
        print(f"  - {paper_id}: the PDF is gone, so its chunks were removed")

    if args.reset:
        from .db.repo import get_repo
        from .learn.corrections import republish_all
        put_back = republish_all(get_repo(settings), store, embedder.embed, settings)
        if put_back:
            print(f"  + {put_back} approved correction(s) put back into the collection")

    print(f"\n{report.summary()}; the collection now holds {store.count()} chunk(s).")
    if report.failed:
        print("A file that failed keeps the chunks it already had. Fix it and ingest again.")
    return 1 if report.failed else 0

# ------------------------------------------------------------------------ ask

def _ask(settings: Settings, args) -> int:
    from .models import Subject
    from .tutor.agent import Tutor
    from .tutor.context import Turn
    from .tutor.llm import OllamaNotRunning, get_llm
    from .retrieve.retriever import get_retriever

    try:
        subject = Subject(args.subject)
    except ValueError:
        print(f"biobot: --subject must be one of {', '.join(s.value for s in Subject)}",
              file=sys.stderr)
        return 2

    llm = get_llm(settings)
    try:
        llm.check()
    except OllamaNotRunning as e:
        print(f"biobot: {e}", file=sys.stderr)
        return 2

    retriever = get_retriever(settings)
    if retriever.store.count() == 0:
        print("biobot: the store is empty. Run `biobot ingest` first, or every question "
              "grades as not covered.", file=sys.stderr)
        return 2
    tutor = Tutor(retriever, llm, settings)

    if args.question:
        return _one(tutor, " ".join(args.question), subject)
    return _conversation(tutor, subject, settings)

def _one(tutor, question: str, subject, history=None) -> int:
    from .tutor.agent import Answer
    answer = None
    for piece in tutor.stream(question, subject, history or []):
        if isinstance(piece, Answer):
            answer = piece
        else:
            print(piece, end="", flush=True)
    print()
    if answer is None:
        return 1
    print(f"\n[{answer.coverage.label}, best match {answer.top_similarity:.2f}]")
    if answer.computed:
        print(f"[arithmetic in Python: {'; '.join(answer.computed)}]")
    if answer.used_correction:
        print("[an approved correction was used]")
    for i, citation in enumerate(answer.citations, start=1):
        print(f"  [{i}] {citation}")
    if not answer.citations:
        print("  (no sources: the papers do not cover this)")
    return 0

def _conversation(tutor, subject, settings: Settings) -> int:
    from .tutor.agent import Answer
    from .tutor.context import Turn
    print(f"biobot, {subject.value}. Type a question, `clear` to forget the conversation, "
          "or Ctrl-D to leave.")
    history: list[Turn] = []
    while True:
        try:
            question = input("\n> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return 0
        if not question:
            continue
        if question in ("exit", "quit"):
            return 0
        if question == "clear":
            history.clear()
            print("(the conversation is forgotten; the next question starts fresh)")
            continue
        answer = None
        for piece in tutor.stream(question, subject, history):
            if isinstance(piece, Answer):
                answer = piece
            else:
                print(piece, end="", flush=True)
        print()
        if answer is not None:
            print(f"\n[{answer.coverage.label}, best match {answer.top_similarity:.2f}]")
            for i, citation in enumerate(answer.citations, start=1):
                print(f"  [{i}] {citation}")
            history.append(Turn("user", question))
            history.append(Turn("assistant", answer.text))
            history[:] = history[-settings.history_turns * 2:]

# ---------------------------------------------------------------------- serve

def _serve(settings: Settings, args) -> int:
    from .api.app import serve
    print(f"biobot on http://{settings.host}:{settings.port}  "
          f"(model {settings.ollama_model}, collection {settings.collection})")
    if not settings.auto_approve:
        print("Corrections need approving before they are used (BIOBOT_AUTO_APPROVE=false).")
    try:
        serve(settings, reload=args.reload)
    except ValueError as e:
        print(f"biobot: {e}", file=sys.stderr)
        return 2
    return 0

# ----------------------------------------------------------------------- eval

def _eval(settings: Settings, args) -> int:
    from .db.repo import get_repo
    from .evals import report as reporting
    from .evals.run import run_eval

    def progress(done: int, total: int, result) -> None:
        mark = "pass" if result.passed else "FAIL"
        print(f"  {done:>4}/{total}  {mark}  {result.id}  {result.detail}")

    report = run_eval(settings, repo=get_repo(settings), split=args.split,
                      limit=args.limit, on_case=None if args.quiet else progress)
    print()
    print(reporting.summarise(report.to_dict()))
    previous = reporting.latest(settings.var_dir, args.split, skip=1)
    if previous is not None:
        print("\nagainst the run before it:")
        print("  " + reporting.compare(report.to_dict(), reporting.load(previous)))
    return 0 if report.cases and not report.errors else 1

COMMANDS = {"init": _init, "config": _config, "ingest": _ingest,
            "ask": _ask, "serve": _serve, "eval": _eval}

def _parser() -> argparse.ArgumentParser:
    p = argparse.ArgumentParser(
        prog="biobot",
        description="A local RAG tutor for Cambridge AS Biology, Chemistry and Physics.",
        epilog="Settings come from .env and the environment; see .env.example.")
    p.add_argument("--version", action="version", version=f"biobot {__version__}")
    sub = p.add_subparsers(dest="command", metavar="command")
    sub.add_parser("init", help="create the data folders")
    sub.add_parser("config", help="print every setting as it resolved")

    ingest = sub.add_parser("ingest", help="read the PDFs and index them")
    ingest.add_argument("--reset", action="store_true",
                        help="drop the collection and rebuild it. Needed after EMBED_MODEL changes")
    ingest.add_argument("--only", metavar="TEXT",
                        help="only files whose name contains this, for working on one paper")

    ask = sub.add_parser("ask", help="ask a question, or start a conversation")
    ask.add_argument("question", nargs="*", help="the question; omit it for a conversation")
    ask.add_argument("--subject", default="biology",
                     help="biology, chemistry or physics. This is the retrieval filter")

    serve = sub.add_parser("serve", help="run the local web app")
    serve.add_argument("--reload", action="store_true", help="restart when the code changes")

    evaluate = sub.add_parser("eval", help="score the held-out papers")
    evaluate.add_argument("--split", default="holdout", choices=["holdout", "practice"],
                          help="only 'holdout' counts as a score")
    evaluate.add_argument("--limit", type=int, default=None, help="stop after this many cases")
    evaluate.add_argument("--quiet", action="store_true", help="only print the summary")
    return p

def main(argv: list[str] | None = None) -> int:
    parser = _parser()
    args = parser.parse_args(argv)
    if args.command is None:
        parser.print_help()
        return 1
    try:
        settings = get_settings()
    except ValueError as e:        # a bad value in .env: say which, don't traceback
        print(f"biobot: {e}", file=sys.stderr)
        return 2
    try:
        return COMMANDS[args.command](settings, args)
    except KeyboardInterrupt:
        print()
        return 130

if __name__ == "__main__":
    sys.exit(main())
