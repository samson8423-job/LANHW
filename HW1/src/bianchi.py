"""飽和 Throughput 與碰撞機率的理論計算。

方法：G. Bianchi, "Performance Analysis of the IEEE 802.11 Distributed
Coordination Function," IEEE JSAC, vol. 18, no. 3, 2000。
原文假設可以無限重傳；這裡加上重傳上限（最多傳 retry_limit + 1 次）與 CWmax。

保留原始模型的倒數方式：每經過一個 virtual slot（閒置、成功或碰撞），
backoff 都減 1。模擬器則在通道忙碌時凍結 backoff，兩者因此會有差距。
時間參數與模擬器共用 config.py。
"""

from config import Config
from simulator import contention_window, exchange_times_us


def attempt_probability(cfg, p):
    """給定碰撞機率 p，一個 STA 在任一 virtual slot 傳送的機率 τ。

    第 i 個 backoff stage (i = 0..retry_limit) 進入的機會正比於 p^i，
    在該 stage 平均停留 (W_i + 1) / 2 個 virtual slot、傳送 1 次。
    """
    attempts = 0.0
    slots = 0.0
    for stage in range(cfg.retry_limit + 1):
        window = contention_window(cfg, stage) + 1      # W_i = CW + 1
        attempts += p ** stage
        slots += p ** stage * (window + 1) / 2
    return attempts / slots


def solve(cfg, n_sta):
    """解 τ 與 p 的固定點：p = 1 - (1 - τ)^(n-1)。"""
    low, high = 0.0, 1.0
    for _ in range(100):        # 二分法
        p = (low + high) / 2
        implied = 1 - (1 - attempt_probability(cfg, p)) ** (n_sta - 1)
        # p 越大 → τ 越小 → implied 越小，所以只有一個交點
        if implied > p:
            low = p
        else:
            high = p
    return attempt_probability(cfg, p), p


def saturation(n_sta, rts, cfg=Config()):
    """回傳飽和狀態的 τ、碰撞機率與 Throughput (Mbps)。"""
    tau, p = solve(cfg, n_sta)
    t_success, t_collision = exchange_times_us(cfg, rts)

    p_idle = (1 - tau) ** n_sta                     # 這個 slot 沒人傳
    p_success = n_sta * tau * (1 - tau) ** (n_sta - 1)  # 剛好一人傳
    p_collision = 1 - p_idle - p_success            # 兩人以上傳

    # Throughput = 每個 virtual slot 平均送出的 payload / 平均長度
    mean_slot_us = (p_idle * cfg.slot_us
                    + p_success * t_success
                    + p_collision * t_collision)
    throughput = p_success * cfg.payload_bytes * 8 / mean_slot_us   # bits/μs = Mbps

    return {"tau": tau, "collision_probability": p, "throughput_mbps": throughput}
