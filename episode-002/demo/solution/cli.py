"""Command line interface."""
import argparse

from . import parser, stats


def build_parser():
    p = argparse.ArgumentParser(prog="loglens", description="Summarize a web server access log.")
    p.add_argument("file", help="log file to read")
    p.add_argument("-n", type=int, default=3, help="rows to show in each list")
    p.add_argument("--status", help="only this status: 404, or a class such as 5xx")
    return p


def main(argv=None):
    args = build_parser().parse_args(argv)
    with open(args.file, encoding="utf-8") as f:
        entries = parser.parse(f)
    if args.status is not None:
        try:
            entries = stats.by_status(entries, args.status)
        except ValueError as e:
            build_parser().error(str(e))
    print(f"requests: {len(entries)}")
    print(f"errors: {stats.error_rate(entries):.1%}")
    print("top paths:")
    for path, count in stats.top_paths(entries, args.n):
        print(f"  {count:4} {path}")
    print("largest:")
    for e in stats.largest(entries, args.n):
        print(f"  {e['size']:8} {e['path'].split('?')[0]}")
    return 0
