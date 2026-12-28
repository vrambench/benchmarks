import contextlib
import io
import unittest

from loglens import cli, parser, stats


def load():
    with open("sample.log", encoding="utf-8") as f:
        return parser.parse(f)


class ParserTest(unittest.TestCase):
    def test_reads_a_request(self):
        e = load()[0]
        self.assertEqual((e["ip"], e["path"], e["status"], e["size"]), ("10.0.0.1", "/", 200, 5120))

    def test_skips_other_lines(self):
        self.assertEqual(parser.parse(["not a log line", ""]), [])


class StatsTest(unittest.TestCase):
    def test_top_paths(self):
        self.assertIn(("/search", 2), stats.top_paths(load()))

    def test_largest(self):
        self.assertEqual(stats.largest(load(), 1)[0]["path"], "/video.mp4")


class CliTest(unittest.TestCase):
    def test_prints_a_summary(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(cli.main(["sample.log"]), 0)
        self.assertIn("requests:", out.getvalue())
