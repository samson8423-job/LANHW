"""正式實驗（模擬器一律用預設模式：通道忙碌時凍結 backoff）。

在 HW1 資料夾執行：python src/run_experiments.py
輸出：
  results/raw.csv           兩個實驗的原始結果，每個種子一列
  results/summary.csv       λ 掃描的平均值與 95% 信賴區間
  results/eight_cases.csv   作業指定的八組
  results/length_sweep.csv  封包長度實驗（含 Bianchi 理論值供對照）
"""

import csv
import itertools
import math
import statistics
from multiprocessing import Pool
from pathlib import Path

from bianchi import saturation
from config import Config
from simulator import exchange_times_us, frame_time_us, simulate

RESULTS = Path(__file__).resolve().parent.parent / "results"
SEEDS = range(1, 11)
T_95 = 2.262                    # t 分布 97.5% 分位數，自由度 9（10 個種子）
STA_LIST = (5, 20)
RTS_LIST = (False, True)

RATES = range(100, 1001, 100)   # λ 掃描
ASSIGNED_RATES = (200, 800)     # 作業指定
# 2296 + 8 bytes LLC/SNAP = 2304，即 MSDU 上限；1600–1800 用來找 RTS/CTS 的轉折點
LENGTHS = (500, 1000, 1500, 1600, 1700, 1800, 2000, 2296)
LENGTH_RATE = 2000              # 封包長度實驗固定在飽和
SATURATED_DROP_RATE = 0.01      # 佇列丟包率超過 1% 視為飽和（SPEC.md (f)）

METRICS = ("throughput_mbps", "collision_probability", "avg_delay_ms",
           "queue_drop_rate", "retry_drop_rate",
           "airtime_success", "airtime_collision", "airtime_idle")
COUNTS = ("arrivals", "delivered", "queue_drops", "retry_drops",
          "attempts", "collided_attempts", "collision_events")


def load_mbps(packets_per_s, payload_bytes):
    return packets_per_s * payload_bytes * 8 / 1e6


def run_one(job):
    experiment, n_sta, rts, rate, length, seed = job
    cfg = Config(payload_bytes=length)      # 傳輸時間由 L 重新計算
    result = simulate(n_sta, rate, rts, seed, cfg)
    return {
        "experiment": experiment, "sta": n_sta, "rts": "on" if rts else "off",
        "lambda": rate, "payload_bytes": length, "seed": seed,
        "offered_load_mbps": load_mbps(n_sta * rate, length),           # 名目值
        "generated_load_mbps": load_mbps(result["arrivals"] / cfg.duration_s, length),
        **{key: result[key] for key in METRICS + COUNTS},
    }


def summarize(runs):
    """同一情境的 10 個種子 → 平均值與 95% 信賴區間半寬。"""
    key = ("experiment", "sta", "rts", "lambda", "payload_bytes")
    groups = {}
    for run in runs:
        groups.setdefault(tuple(run[k] for k in key), []).append(run)

    rows = []
    for values, group in groups.items():
        row = dict(zip(key, values))
        row["seeds"] = len(group)
        row["offered_load_mbps"] = group[0]["offered_load_mbps"]
        row["generated_load_mbps"] = statistics.mean(r["generated_load_mbps"] for r in group)
        for metric in METRICS:
            data = [r[metric] for r in group]
            row[metric] = statistics.mean(data)
            row[f"{metric}_ci95"] = T_95 * statistics.stdev(data) / math.sqrt(len(data))
        row["saturated"] = "yes" if row["queue_drop_rate"] > SATURATED_DROP_RATE else "no"
        rows.append(row)
    return rows


def eight_cases(summary):
    """作業指定的八組，欄位改成中文。"""
    rows = []
    for r in summary:
        if r["lambda"] not in ASSIGNED_RATES:
            continue
        row = {"STA": r["sta"], "λ_packets/s/STA": r["lambda"], "RTS/CTS": r["rts"],
               "總輸入負載_Mbps": r["offered_load_mbps"],
               "是否飽和": "是" if r["saturated"] == "yes" else "否"}
        for metric in METRICS:
            row[metric] = r[metric]
            row[f"{metric}_ci95"] = r[f"{metric}_ci95"]
        rows.append(row)
    return rows


def add_length_details(rows):
    """附上各長度的傳輸時間和 Bianchi 理論值，方便檢查。"""
    for row in rows:
        cfg = Config(payload_bytes=row["payload_bytes"])
        rts = row["rts"] == "on"
        row["data_time_us"] = frame_time_us(
            cfg, cfg.payload_bytes + cfg.mac_overhead_bytes,
            cfg.ndbps_data, cfg.plcp_data_us)
        row["success_time_us"], row["collision_time_us"] = exchange_times_us(cfg, rts)
        theory = saturation(row["sta"], rts, cfg)["throughput_mbps"]
        row["bianchi_throughput_mbps"] = theory
        row["bianchi_error_pct"] = (row["throughput_mbps"] - theory) / theory * 100
    return rows


def add_rts_gain(rows, runs):
    """RTS 開減 RTS 關的 Throughput 差：同一種子兩兩相減後，取平均與 95% CI。"""
    throughput = {(r["sta"], r["payload_bytes"], r["rts"], r["seed"]): r["throughput_mbps"]
                  for r in runs if r["experiment"] == "length_sweep"}
    for row in rows:
        diff = [throughput[(row["sta"], row["payload_bytes"], "on", seed)]
                - throughput[(row["sta"], row["payload_bytes"], "off", seed)]
                for seed in SEEDS]
        row["rts_gain_mbps"] = statistics.mean(diff)
        row["rts_gain_mbps_ci95"] = T_95 * statistics.stdev(diff) / math.sqrt(len(diff))
    return rows


def write_csv(path, rows):
    # utf-8-sig：讓 Excel 正確顯示中文欄位
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def main():
    RESULTS.mkdir(exist_ok=True)
    default_length = Config().payload_bytes
    jobs = [("rate_sweep", n, rts, rate, default_length, seed)
            for n, rts, rate, seed in itertools.product(STA_LIST, RTS_LIST, RATES, SEEDS)]
    jobs += [("length_sweep", n, rts, LENGTH_RATE, length, seed)
             for n, rts, length, seed in itertools.product(STA_LIST, RTS_LIST, LENGTHS, SEEDS)]

    with Pool() as pool:            # map 會保持 jobs 的順序
        runs = pool.map(run_one, jobs)
    write_csv(RESULTS / "raw.csv", runs)

    summary = summarize(runs)
    rate_rows = [r for r in summary if r["experiment"] == "rate_sweep"]
    write_csv(RESULTS / "summary.csv", rate_rows)
    write_csv(RESULTS / "eight_cases.csv", eight_cases(rate_rows))
    length_rows = add_length_details([r for r in summary if r["experiment"] == "length_sweep"])
    write_csv(RESULTS / "length_sweep.csv", add_rts_gain(length_rows, runs))
    print(f"完成 {len(runs)} 次模擬")


if __name__ == "__main__":
    main()
