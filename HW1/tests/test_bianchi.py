"""Bianchi 理論計算的測試。"""

import os
import sys
import unittest
from dataclasses import replace

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from bianchi import attempt_probability, saturation, solve     # noqa: E402
from config import Config                                      # noqa: E402

CFG = Config()


class TestBianchi(unittest.TestCase):

    def test_single_station(self):
        # 只有一個 STA：不會碰撞，Throughput = 12000 / (T_success + 7.5 slots)
        for rts, t_success in ((False, 306), (True, 394)):
            with self.subTest(rts=rts):
                r = saturation(1, rts)
                self.assertAlmostEqual(r["collision_probability"], 0, places=9)
                self.assertAlmostEqual(r["throughput_mbps"],
                                       12000 / (t_success + 7.5 * CFG.slot_us), places=9)

    def test_matches_paper_closed_form_without_retry_limit(self):
        # 重傳上限放很大時，τ 應等於原文 eq.(7)：W = 16、m = 6
        cfg = replace(CFG, retry_limit=500)
        w, m = 16, 6
        for p in (0.1, 0.3, 0.4):
            with self.subTest(p=p):
                paper = (2 * (1 - 2 * p)
                         / ((1 - 2 * p) * (w + 1) + p * w * (1 - (2 * p) ** m)))
                self.assertAlmostEqual(attempt_probability(cfg, p), paper, places=9)

    def test_fixed_point(self):
        for n in (5, 10, 20):
            with self.subTest(n=n):
                tau, p = solve(CFG, n)
                self.assertAlmostEqual(p, 1 - (1 - tau) ** (n - 1), places=9)
                self.assertAlmostEqual(tau, attempt_probability(CFG, p), places=9)


if __name__ == "__main__":
    unittest.main()
