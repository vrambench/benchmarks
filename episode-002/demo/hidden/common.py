import contextlib, copy, io, unittest
from loglens import cli, parser, stats
F = '10.0.0.{} - - [22/Dec/2026:10:00:{:02} +0000] "GET {} HTTP/1.1" {} {} "-" "x"'
def make(*rows):
    return parser.parse([F.format(i, i, *r) for i, r in enumerate(rows, 1)])
def run(*args):
    out, err = io.StringIO(), io.StringIO()
    with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
        try:
            code = cli.main(list(args))
        except SystemExit as e:
            code = e.code
    return code, out.getvalue(), err.getvalue()
