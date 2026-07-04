"""Command line entry point for the ragidx keyword index."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from ragidx.index import build, search, stats

DEFAULT_DB = "idx.db"


def cmd_build(args) -> int:
    root = Path(args.notes)
    if not root.is_dir():
        print(f"notes directory not found: {root}", file=sys.stderr)
        return 2
    report = build(root, args.db, rebuild=args.rebuild)
    print(report.summary())
    return 0


def cmd_search(args) -> int:
    hits = search(args.db, args.query, limit=args.top)
    if not hits:
        print("no matches")
        return 1
    if args.json:
        print(json.dumps([hit.as_dict() for hit in hits], indent=2))
        return 0
    for rank, hit in enumerate(hits, start=1):
        print(f"{rank}. {hit.title} ({hit.path}) score={hit.score:.3f}")
        print(f"   {hit.snippet}")
    return 0


def cmd_stats(args) -> int:
    print(json.dumps(stats(args.db), indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="ragidx", description="keyword index over local notes"
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_build = sub.add_parser("build", help="index a notes directory")
    p_build.add_argument("notes", help="directory to walk")
    p_build.add_argument("--db", default=DEFAULT_DB, help="sqlite file to write")
    p_build.add_argument("--rebuild", action="store_true", help="drop the index first")
    p_build.set_defaults(func=cmd_build)

    p_search = sub.add_parser("search", help="look up notes by keyword")
    p_search.add_argument("query", help="words to look for")
    p_search.add_argument("-k", "--top", type=int, default=5, help="number of hits")
    p_search.add_argument("--json", action="store_true", help="emit machine readable output")
    p_search.add_argument("--db", default=DEFAULT_DB, help="sqlite file to read")
    p_search.set_defaults(func=cmd_search)

    p_stats = sub.add_parser("stats", help="print index counters")
    p_stats.add_argument("--db", default=DEFAULT_DB, help="sqlite file to read")
    p_stats.set_defaults(func=cmd_stats)
    return parser


def main(argv=None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    if getattr(args, "top", 1) < 1:
        parser.error("--top must be at least 1")
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
