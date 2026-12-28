"""802.11 DCF 上行模擬器（規格見 SPEC.md）。

所有 STA 彼此聽得到、通道無誤碼，所以全部 STA 共用同一條時間軸：
時間只會停在「slot 邊界」，每個邊界不是有人傳送，就是閒置。
"""

import argparse
import heapq
import math
import random
from collections import deque

from config import Config

US_PER_S = 1_000_000


def frame_time_us(cfg, size_bytes, ndbps, plcp_us):
    """OFDM 只能傳整數個 symbol，所以要無條件進位。"""
    bits = cfg.service_bits + 8 * size_bytes + cfg.tail_bits
    return plcp_us + math.ceil(bits / ndbps) * cfg.symbol_us


def exchange_times_us(cfg, rts):
    """回傳 (成功占用時間, 碰撞占用時間)，兩者都包含結尾的 DIFS。"""
    data = frame_time_us(cfg, cfg.payload_bytes + cfg.mac_overhead_bytes,
                         cfg.ndbps_data, cfg.plcp_data_us)
    ack = frame_time_us(cfg, cfg.ack_bytes, cfg.ndbps_control, cfg.plcp_control_us)
    if not rts:
        success = data + cfg.sifs_us + ack + cfg.difs_us
        # 碰撞的是 DATA，傳送端等不到 ACK（逾時以 SIFS + ACK 近似）
        collision = data + cfg.sifs_us + ack + cfg.difs_us
    else:
        rts_t = frame_time_us(cfg, cfg.rts_bytes, cfg.ndbps_control, cfg.plcp_control_us)
        cts = frame_time_us(cfg, cfg.cts_bytes, cfg.ndbps_control, cfg.plcp_control_us)
        success = (rts_t + cfg.sifs_us + cts + cfg.sifs_us
                   + data + cfg.sifs_us + ack + cfg.difs_us)
        # 碰撞的只有 RTS，傳送端等不到 CTS
        collision = rts_t + cfg.sifs_us + cts + cfg.difs_us
    return success, collision


def contention_window(cfg, retry):
    """第 retry 次重傳的 CW：每次加倍，最大到 CWmax。"""
    return min((cfg.cw_min + 1) * 2 ** retry - 1, cfg.cw_max)


class Station:
    def __init__(self):
        self.queue = deque()    # 存每個封包的到達時間，最前面的是正在傳的
        self.backoff = 0        # 剩餘的 backoff slot 數
        self.retry = 0          # 目前封包已經失敗幾次


def simulate(n_sta, rate, rts, seed, cfg=Config(), busy_slot_countdown=False):
    """模擬一個情境。rate 是每個 STA 的 λ (packets/s)。

    busy_slot_countdown 只用於和 Bianchi 模型對照（診斷用）：開啟後，
    通道忙碌一次也讓 backoff 減 1。預設關閉，也就是標準 DCF 的凍結。
    """
    if n_sta < 1 or rate <= 0:
        raise ValueError("n_sta 至少為 1，rate 必須大於 0")

    start = round(cfg.warmup_s * US_PER_S)              # 統計開始
    end = start + round(cfg.duration_s * US_PER_S)      # 統計結束
    t_success, t_collision = exchange_times_us(cfg, rts)

    # 亂數：每個 STA 的到達各用一組，backoff 另用一組。
    # 同一個 seed 下，RTS 開和關看到的封包到達時間完全相同。
    arrival_rng = [random.Random(f"{seed}-arrival-{i}") for i in range(n_sta)]
    backoff_rng = random.Random(f"{seed}-backoff")

    stations = [Station() for _ in range(n_sta)]
    mean_gap_us = US_PER_S / rate
    # Poisson 到達 = 到達間隔是指數分布；heap 讓最早到達的排最前面
    arrivals = [(arrival_rng[i].expovariate(1.0) * mean_gap_us, i) for i in range(n_sta)]
    heapq.heapify(arrivals)

    count = dict(arrivals=0, delivered=0, queue_drops=0, retry_drops=0,
                 attempts=0, collided_attempts=0, collision_events=0)
    airtime = dict(success=0, collision=0, idle=0)
    delay_sum_us = 0.0

    def in_window(time):
        return start <= time < end

    def add_airtime(kind, begin, finish):
        airtime[kind] += max(0, min(finish, end) - max(begin, start))

    def draw_backoff(sta):
        sta.backoff = backoff_rng.randint(0, contention_window(cfg, sta.retry))

    def admit_arrivals(until, medium_idle):
        """把 until 之前到達的封包放進佇列。"""
        while arrivals[0][0] <= until:
            time, i = heapq.heappop(arrivals)
            next_time = time + arrival_rng[i].expovariate(1.0) * mean_gap_us
            heapq.heappush(arrivals, (next_time, i))
            sta = stations[i]
            if in_window(time):
                count["arrivals"] += 1
            if len(sta.queue) >= cfg.queue_limit:       # 佇列滿了就丟掉
                if in_window(time):
                    count["queue_drops"] += 1
                continue
            # 空佇列收到封包、backoff 已數完、但通道忙碌：要先抽一次 backoff。
            # 通道閒置則不抽，下一個 slot 邊界直接傳。
            if not sta.queue and sta.backoff == 0 and not medium_idle:
                draw_backoff(sta)
            sta.queue.append(time)

    t = 0   # 目前的 slot 邊界
    while t < end:
        # 只有佇列有封包、而且 backoff 數到 0 的 STA 會傳送
        senders = [s for s in stations if s.queue and s.backoff == 0]

        if not senders:
            # 閒置：一次跳過多個 slot，直到有人數到 0 或有新封包到達
            slots = math.ceil((arrivals[0][0] - t) / cfg.slot_us)
            for s in stations:
                if s.queue:
                    slots = min(slots, s.backoff)
            for s in stations:      # 閒置時所有 STA 的 backoff 一起倒數
                s.backoff = max(0, s.backoff - slots)
            add_airtime("idle", t, t + slots * cfg.slot_us)
            t += slots * cfg.slot_us
            admit_arrivals(t, medium_idle=True)
            continue

        # 有人傳送：通道忙碌，其他 STA 的 backoff 凍結（完全不更動）
        if busy_slot_countdown:     # 診斷用：改成 Bianchi 模型的倒數方式
            for s in stations:
                if s not in senders:
                    s.backoff = max(0, s.backoff - 1)
        collided = len(senders) > 1     # 兩個以上同時傳就是碰撞
        duration = t_collision if collided else t_success
        done = t + duration - cfg.difs_us   # 收到 ACK 或逾時的時刻
        add_airtime("collision" if collided else "success", t, t + duration)
        if in_window(t):
            count["attempts"] += len(senders)
            if collided:
                count["collided_attempts"] += len(senders)
                count["collision_events"] += 1

        admit_arrivals(done, medium_idle=False)

        for s in senders:
            if collided:
                s.retry += 1
                if s.retry > cfg.retry_limit:       # 超過重傳上限：丟棄
                    s.queue.popleft()
                    s.retry = 0                     # CW 回到 CWmin
                    if in_window(done):
                        count["retry_drops"] += 1
            else:
                arrived = s.queue.popleft()
                s.retry = 0                         # CW 回到 CWmin
                if in_window(done):
                    # 暖機期間到達、統計期間完成的封包也算進延遲
                    count["delivered"] += 1
                    delay_sum_us += done - arrived
            draw_backoff(s)     # 重傳的 backoff，或傳完後的 post-backoff

        admit_arrivals(t + duration, medium_idle=False)     # DIFS 期間
        t += duration

    def ratio(a, b):
        return a / b if b else None     # 分母是 0 代表沒有資料

    window_us = end - start
    delay_us = ratio(delay_sum_us, count["delivered"])
    return {
        "throughput_mbps": count["delivered"] * cfg.payload_bytes * 8 / window_us,
        "collision_probability": ratio(count["collided_attempts"], count["attempts"]),
        "avg_delay_ms": None if delay_us is None else delay_us / 1000,
        "queue_drop_rate": ratio(count["queue_drops"], count["arrivals"]),
        "retry_drop_rate": ratio(count["retry_drops"], count["arrivals"]),
        "airtime_success": airtime["success"] / window_us,
        "airtime_collision": airtime["collision"] / window_us,
        "airtime_idle": airtime["idle"] / window_us,
        **count,
    }


def main():
    parser = argparse.ArgumentParser(description="802.11 DCF 模擬（單一情境）")
    parser.add_argument("--sta", type=int, required=True, help="STA 數量")
    parser.add_argument("--rate", type=float, required=True, help="每個 STA 的 λ (packets/s)")
    parser.add_argument("--rts", action="store_true", help="啟用 RTS/CTS")
    parser.add_argument("--seed", type=int, required=True, help="亂數種子")
    args = parser.parse_args()

    for name, value in simulate(args.sta, args.rate, args.rts, args.seed).items():
        print(f"{name:24s}{value}")


if __name__ == "__main__":
    main()
