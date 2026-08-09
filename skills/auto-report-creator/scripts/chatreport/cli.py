"""Command line interface: chat log in, report out."""

from __future__ import annotations

import argparse
import os
import sys
from typing import List, Optional

from . import __version__
from .analyzer import analyze
from .models import Conversation
from .parsers import ParseError, parse
from .redact import merge_counts, redact
from .renderers import TEMPLATES, render

EXTENSION = {"markdown": ".md", "md": ".md", "html": ".html", "json": ".json"}


def _read_input(path: str) -> str:
    if path == "-":
        return sys.stdin.read()
    with open(path, "r", encoding="utf-8", errors="replace") as handle:
        return handle.read()


def _slugify(text: str, fallback: str = "chat-report") -> str:
    """ASCII-safe filename stem.

    Non-ASCII titles (Japanese, emoji) are dropped rather than transliterated, so
    generated paths stay portable across filesystems and CI runners.
    """
    keep = []
    for char in text.lower().strip():
        if char.isascii() and char.isalnum():
            keep.append(char)
        elif char in " -_/\\." and keep and keep[-1] != "-":
            keep.append("-")
    slug = "".join(keep).strip("-")[:60]
    return slug or fallback


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="chatreport",
        description="Generate a structured report from a chat transcript.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "examples:\n"
            "  chatreport chat.md\n"
            "  pbpaste | chatreport - --template technical\n"
            "  chatreport export.json --format html --out report.html\n"
            "  chatreport chat.txt --format markdown,json --out-dir reports/\n"
        ),
    )
    parser.add_argument("input", nargs="?", default="-", help="transcript path, or - for stdin (default)")
    parser.add_argument(
        "-t", "--template", default="executive", choices=list(TEMPLATES),
        help="report shape (default: executive)",
    )
    parser.add_argument(
        "-f", "--format", default="markdown",
        help="markdown, html, json - comma separated for several (default: markdown)",
    )
    parser.add_argument("-o", "--out", help="write to this file instead of stdout")
    parser.add_argument("--out-dir", help="write generated files into this directory")
    parser.add_argument("--title", help="override the report title")
    parser.add_argument("--lang", choices=["en", "ja"], help="force output language")
    parser.add_argument("--max-topics", type=int, default=6, help="topics to extract (default: 6)")
    parser.add_argument("--max-items", type=int, default=8, help="items per section (default: 8)")
    parser.add_argument("--front-matter", action="store_true", help="prepend YAML front matter to markdown")
    parser.add_argument("--no-redact", action="store_true", help="disable secret and PII redaction")
    parser.add_argument("--stats-only", action="store_true", help="print conversation stats as JSON and exit")
    parser.add_argument("--quiet", action="store_true", help="suppress progress messages on stderr")
    parser.add_argument("--version", action="version", version="chatreport %s" % __version__)
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    args = build_parser().parse_args(argv)

    try:
        raw = _read_input(args.input)
    except OSError as exc:
        print("error: cannot read input: %s" % exc, file=sys.stderr)
        return 2

    if not raw.strip():
        print("error: input is empty (pipe a transcript or pass a file path)", file=sys.stderr)
        return 2

    redactions = {}
    if not args.no_redact:
        raw, redactions = redact(raw, enabled=True)

    source = "stdin" if args.input == "-" else os.path.basename(args.input)
    try:
        conversation: Conversation = parse(raw, source=source)
    except ParseError as exc:
        print("error: %s" % exc, file=sys.stderr)
        print(
            "hint: supported inputs are ChatGPT/Claude JSON exports, JSONL, or text with\n"
            "      speaker labels such as 'User:' and 'Assistant:'.",
            file=sys.stderr,
        )
        return 1

    if args.input != "-" and not conversation.title:
        stem = os.path.splitext(os.path.basename(args.input))[0]
        conversation.title = stem.replace("-", " ").replace("_", " ").strip()

    # No speaker labels means the whole file collapsed into one turn. The report is
    # still useful, but per-speaker sections will be thin - say so rather than
    # silently producing a shallow result.
    if len(conversation) == 1 and conversation.source_format == "text" and not args.quiet:
        print(
            "warning: no speaker labels detected; treating the input as a single message.\n"
            "         add 'User:' / 'Assistant:' prefixes for per-turn analysis.",
            file=sys.stderr,
        )

    analysis = analyze(
        conversation,
        max_topics=max(1, args.max_topics),
        max_items=max(1, args.max_items),
        redactions=redactions,
    )
    if args.title:
        analysis.title = args.title
    if args.lang:
        analysis.language = args.lang

    if args.stats_only:
        import json

        print(json.dumps(analysis.stats, ensure_ascii=False, indent=2))
        return 0

    formats = [f.strip().lower() for f in args.format.split(",") if f.strip()]
    for fmt in formats:
        if fmt not in EXTENSION:
            print("error: unknown format %r (expected markdown, html or json)" % fmt, file=sys.stderr)
            return 2

    outputs = {fmt: render(analysis, fmt, args.template, args.front_matter) for fmt in formats}

    if args.out and len(outputs) > 1:
        print("error: --out works with a single format; use --out-dir for several", file=sys.stderr)
        return 2

    if args.out:
        fmt = formats[0]
        os.makedirs(os.path.dirname(os.path.abspath(args.out)) or ".", exist_ok=True)
        with open(args.out, "w", encoding="utf-8") as handle:
            handle.write(outputs[fmt])
        if not args.quiet:
            print("wrote %s" % args.out, file=sys.stderr)
    elif args.out_dir:
        os.makedirs(args.out_dir, exist_ok=True)
        # Prefer the title; fall back to the input filename so non-ASCII titles
        # still produce a recognizable name.
        fallback = "chat-report"
        if args.input != "-":
            fallback = _slugify(os.path.splitext(os.path.basename(args.input))[0], "chat-report")
        slug = _slugify(analysis.title, fallback)
        for fmt, text in outputs.items():
            path = os.path.join(args.out_dir, "%s-%s%s" % (slug, args.template, EXTENSION[fmt]))
            with open(path, "w", encoding="utf-8") as handle:
                handle.write(text)
            if not args.quiet:
                print("wrote %s" % path, file=sys.stderr)
    else:
        sys.stdout.write("\n".join(outputs[fmt] for fmt in formats))

    if redactions and not args.quiet:
        total = sum(redactions.values())
        print(
            "redacted %d sensitive value(s): %s" % (total, ", ".join(sorted(redactions))),
            file=sys.stderr,
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
