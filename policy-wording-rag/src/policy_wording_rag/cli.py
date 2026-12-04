"""Command line: ask a question, run the evaluation, or write the wording out as Markdown."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .answer import PolicyQA, Settings
from .citations import check
from .corpus import build_corpus, read_markdown, write_markdown

ROOT = Path(__file__).resolve().parents[2]


def load(folder: Path | None) -> list:
    if folder is None:
        return build_corpus()
    files = sorted(folder.glob("LHI-HOME-*.md"))
    if not files:
        raise SystemExit(f"No LHI-HOME-*.md wordings in {folder}")
    return [c for f in files for c in read_markdown(f)]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="policy-rag", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    ask = sub.add_parser("ask", help="answer one question")
    ask.add_argument("question")
    ask.add_argument(
        "--wording-dir",
        type=Path,
        help="read wordings from Markdown instead of the built-in corpus",
    )
    ask.add_argument("--naive", action="store_true", help="use the naive RAG baseline instead")
    ask.add_argument("--threshold", type=float, default=Settings().evidence_threshold)
    ev = sub.add_parser("eval", help="run the evaluation and write reports and charts")
    ev.add_argument("--seed", type=int, default=7)
    wr = sub.add_parser("corpus", help="write the four wordings as Markdown")
    wr.add_argument("--out", type=Path, default=ROOT / "data" / "wordings")
    args = parser.parse_args(argv)

    if args.command == "ask":
        clauses = load(args.wording_dir)
        settings = (
            Settings("naive", chunking="window", mode="bm25", temporal=False, abstain=False)
            if args.naive
            else Settings(evidence_threshold=args.threshold)
        )
        answer = PolicyQA(clauses, settings).ask(args.question)
        print(f"[{answer.kind}] {answer.text}")
        if answer.kind == "answer":
            report = check(
                answer.text,
                {c.cid: c for c in clauses},
                answer.version if settings.temporal else None,
            )
            print(
                f"citations: {', '.join(report.cited)} -> "
                + ("checked" if report.ok else f"FAILED {report}")
            )
        return 0
    if args.command == "eval":
        from .evaluate import run_all
        from .report import markdown_table, write

        report = run_all(args.seed)
        for path in write(report, ROOT / "reports", ROOT / "docs"):
            print(f"wrote {path.relative_to(ROOT)}")
        print(f"\nrefusal threshold (calibrated on dev): {report['threshold']}\n")
        print(markdown_table(report["results"], "test"))
        return 0
    for path in write_markdown(args.out):
        print(f"wrote {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
