"""模擬器測試。執行方式（在 HW1 資料夾）：python -m unittest discover -s tests -v"""

import itertools
import math
import os
import sys
import unittest
from dataclasses import replace

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "src"))

from config import Config                                           # noqa: E402
from simulator import (contention_window, exchange_times_us,        # noqa: E402
                       frame_time_us, simulate)

SEED = 1
CFG = Config()
PAYLOAD_BITS = CFG.payload_bytes * 8


def offered_mbps(n_sta, rate):
    """總輸入量 = STA 數 × λ × L × 8。"""
    return n_sta * rate * PAYLOAD_BITS / 1e6


class TestTiming(unittest.TestCase):
    """算出的時間要和 SPEC.md (d) 一致。"""

    def test_frame_times(self):
        self.assertEqual(frame_time_us(CFG, 1538, CFG.ndbps_data, CFG.plcp_data_us), 228)
        for size in (CFG.ack_bytes, CFG.rts_bytes, CFG.cts_bytes):
            self.assertEqual(
                frame_time_us(CFG, size, CFG.ndbps_control, CFG.plcp_control_us), 28)

    def test_exchange_times(self):
        self.assertEqual(exchange_times_us(CFG, rts=False), (306, 306))
        self.assertEqual(exchange_times_us(CFG, rts=True), (394, 106))

    def test_contention_window(self):
        self.assertEqual([contention_window(CFG, k) for k in range(8)],
                         [15, 31, 63, 127, 255, 511, 1023, 1023])


class TestSingleStation(unittest.TestCase):

    def test_no_collision(self):
        for rate, rts in itertools.product((200, 800, 5000), (False, True)):
            with self.subTest(rate=rate, rts=rts):
                r = simulate(1, rate, rts, SEED)
                self.assertEqual(r["collided_attempts"], 0)
                self.assertEqual(r["airtime_collision"], 0)
                self.assertEqual(r["retry_drops"], 0)

    def test_saturated_throughput_matches_theory(self):
        # 理論值 = 12000 / (T_success + 平均 backoff 7.5 slots)
        for rts in (False, True):
            with self.subTest(rts=rts):
                theory = PAYLOAD_BITS / (exchange_times_us(CFG, rts)[0] + 7.5 * CFG.slot_us)
                r = simulate(1, 5000, rts, SEED)
                self.assertAlmostEqual(r["throughput_mbps"] / theory, 1, delta=0.005)

    def test_very_low_load_delay(self):
        # 通道幾乎都閒置，封包直接傳：延遲約為 DATA + SIFS + ACK = 272 μs，
        # 再加上等下一個 slot 邊界的時間（平均約 4.5 μs）
        r = simulate(1, 10, False, SEED)
        self.assertGreater(r["avg_delay_ms"], 0.272)
        self.assertLess(r["avg_delay_ms"], 0.285)

    def test_overload_delay_matches_full_queue(self):
        # 佇列幾乎全滿時，延遲 ≈ 100 個封包 × 每個封包的服務時間（Little's law）
        theory_ms = CFG.queue_limit * (306 + 7.5 * CFG.slot_us) / 1000
        r = simulate(1, 5000, False, SEED)
        self.assertAlmostEqual(r["avg_delay_ms"] / theory_ms, 1, delta=0.01)


class TestLoad(unittest.TestCase):

    def test_low_load_throughput_equals_input(self):
        rate = 50
        for n_sta, rts in itertools.product((5, 20), (False, True)):
            with self.subTest(n_sta=n_sta, rts=rts):
                r = simulate(n_sta, rate, rts, SEED)
                expected_packets = n_sta * rate * CFG.duration_s
                tolerance = 3 / math.sqrt(expected_packets)     # Poisson 3 個標準差
                self.assertAlmostEqual(
                    r["throughput_mbps"] / offered_mbps(n_sta, rate), 1, delta=tolerance)
                self.assertEqual(r["queue_drops"], 0)

    def test_throughput_never_exceeds_input(self):
        for n_sta, rate, rts in itertools.product((1, 5, 20), (50, 200, 800), (False, True)):
            with self.subTest(n_sta=n_sta, rate=rate, rts=rts):
                r = simulate(n_sta, rate, rts, SEED)
                slack = 3 / math.sqrt(n_sta * rate * CFG.duration_s)
                self.assertLessEqual(r["throughput_mbps"],
                                     offered_mbps(n_sta, rate) * (1 + slack))
                # 也不能超過不含 backoff 和碰撞的理論上限
                self.assertLess(r["throughput_mbps"],
                                PAYLOAD_BITS / exchange_times_us(CFG, rts)[0])


class TestBehaviour(unittest.TestCase):

    def test_same_seed_same_result(self):
        for rts in (False, True):
            with self.subTest(rts=rts):
                self.assertEqual(simulate(5, 800, rts, seed=7), simulate(5, 800, rts, seed=7))

    def test_different_seed_different_result(self):
        self.assertNotEqual(simulate(5, 800, False, seed=7), simulate(5, 800, False, seed=8))

    def test_airtime_fractions_sum_to_one(self):
        for n_sta, rate, rts in itertools.product((1, 5, 20), (50, 800), (False, True)):
            with self.subTest(n_sta=n_sta, rate=rate, rts=rts):
                r = simulate(n_sta, rate, rts, SEED)
                total = r["airtime_success"] + r["airtime_collision"] + r["airtime_idle"]
                self.assertAlmostEqual(total, 1, places=9)

    def test_collision_airtime(self):
        # RTS 關：每次碰撞占 306 μs（DATA 等級）；RTS 開：只占 106 μs（RTS 等級）
        for rts, each_us in ((False, 306), (True, 106)):
            with self.subTest(rts=rts):
                r = simulate(20, 800, rts, SEED)
                measured = r["airtime_collision"] * CFG.duration_s * 1e6
                # 統計期間頭尾各可能切到一次
                self.assertAlmostEqual(measured, r["collision_events"] * each_us,
                                       delta=each_us)

    def test_dropped_after_eight_attempts(self):
        # CW 固定為 0 時兩個 STA 每次都碰撞，每個封包應該剛好傳 8 次後丟棄
        cfg = replace(CFG, cw_min=0, cw_max=0)
        r = simulate(2, 5000, False, SEED, cfg)
        self.assertEqual(r["delivered"], 0)
        self.assertEqual(r["collision_probability"], 1)
        self.assertAlmostEqual(r["attempts"] / r["retry_drops"], 8, delta=0.01)

    def test_drops_counted_separately(self):
        r = simulate(20, 800, False, SEED)
        self.assertGreater(r["queue_drops"], 0)
        self.assertEqual(r["queue_drop_rate"], r["queue_drops"] / r["arrivals"])
        self.assertEqual(r["retry_drop_rate"], r["retry_drops"] / r["arrivals"])


if __name__ == "__main__":
    unittest.main()
