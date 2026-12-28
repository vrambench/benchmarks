from common import *
R = (("/a", 200, 1), ("/b?x=1", 404, 2), ("/c", 500, 3), ("/d", 503, 4))
class T(unittest.TestCase):
    def test_exact(self):
        self.assertEqual([e["status"] for e in stats.by_status(make(*R), "404")], [404])
    def test_class_both_cases(self):
        for s in ("5xx", "5XX"):
            self.assertEqual([e["status"] for e in stats.by_status(make(*R), s)], [500, 503])
    def test_no_match_and_input_kept(self):
        e = make(*R); before = copy.deepcopy(e); self.assertEqual(stats.by_status(e, "301"), []); self.assertEqual(e, before)
    def test_invalid(self):
        # The two values the ticket names.
        for s in ("5x", "abc"):
            with self.subTest(s), self.assertRaises(ValueError):
                stats.by_status(make(*R), s)
    def test_edge_other_invalid(self):
        # Covered only by "any other value": reported apart, does not decide the outcome.
        for s in ("", "5xxx", "4040", "x5x"):
            with self.subTest(s), self.assertRaises(ValueError):
                stats.by_status(make(*R), s)
    def test_whole_report_is_filtered(self):
        code, out, _ = run("sample.log", "--status", "5xx"); self.assertEqual(code, 0)
        self.assertIn("requests: 1\n", out); self.assertIn("errors: 100.0%", out); self.assertNotIn("video.mp4", out); self.assertNotIn("/search", out)
    def test_bad_value_exits_2(self):
        code, out, err = run("sample.log", "--status", "abc"); self.assertEqual(code, 2); self.assertTrue((out + err).strip()); self.assertNotIn("Traceback", out + err)
    def test_default_output_is_the_same(self):
        self.assertEqual(run("sample.log")[1], "requests: 6\nerrors: 16.7%\ntop paths:\n     2 /search\n     1 /\n     1 /login\nlargest:\n     88000 /video.mp4\n      5120 /\n      1100 /search\n")
