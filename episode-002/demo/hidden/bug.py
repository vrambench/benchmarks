from common import *
class T(unittest.TestCase):
    def test_dash_is_zero(self):
        e = parser.parse_line(F.format(1, 1, "/a", 304, "-"))
        self.assertEqual((e["status"], e["size"]), (304, 0)); self.assertIsInstance(e["size"], int)
    def test_numbers_still_work(self):
        self.assertEqual([e["size"] for e in make(("/a", 200, 0), ("/b", 200, 12345))], [0, 12345])
    def test_other_lines_are_skipped(self):
        self.assertEqual(parser.parse(["nope", "", F.format(1, 1, "/a", "xx", 5)]), [])
    def test_largest_still_sorts(self):
        self.assertEqual([e["size"] for e in stats.largest(make(("/a", 304, "-"), ("/b", 200, 7)), 2)], [7, 0])
    def test_report(self):
        code, out, _ = run("sample.log"); self.assertEqual(code, 0); self.assertIn("requests: 8\n", out); self.assertIn("errors: 12.5%", out)
