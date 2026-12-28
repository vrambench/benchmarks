from common import *
import inspect
R = (("/a?x=1", 200, 5), ("/a?y=2", 200, 9), ("/b", 500, 7))
class T(unittest.TestCase):
    def test_largest_keeps_input(self):
        e = make(*R); before = copy.deepcopy(e); stats.largest(e, 2); self.assertEqual(e, before)
    def test_top_paths_keeps_input(self):
        e = make(*R); before = copy.deepcopy(e); stats.top_paths(e); self.assertEqual(e, before)
    def test_error_rate_keeps_input(self):
        e = make(*R); before = copy.deepcopy(e); stats.error_rate(e); self.assertEqual(e, before)
    def test_same_values(self):
        self.assertEqual(stats.top_paths(make(*R)), [("/a", 2), ("/b", 1)])
        self.assertEqual([x["size"] for x in stats.largest(make(*R), 2)], [9, 7]); self.assertAlmostEqual(stats.error_rate(make(*R)), 1 / 3); self.assertEqual(stats.error_rate([]), 0.0)
    def test_same_api(self):
        for f in (stats.top_paths, stats.largest):
            self.assertEqual(str(inspect.signature(f)), "(entries, n=3)")
        self.assertEqual(str(inspect.signature(stats.error_rate)), "(entries)")
