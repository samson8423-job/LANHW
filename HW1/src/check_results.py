"""檢查正式實驗結果有沒有不合理的地方（只讀 results/，不重跑模擬）。

在 HW1 資料夾執行：python src/check_results.py
"""

import csv
from dataclasses import replace
from pathlib import Path

from bianchi import saturation
from config import Config
from simulator import exchange_times_us

RESULTS = Path(__file__).resolve().parent.parent / "results"


def read(name):
    with open(RESULTS / name, encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def num(row, key):
    return float(row[key])


def label(r):
    return f"STA={r['sta']:>2} RTS={r['rts']:3s} λ={r['lambda']:>4} L={r['payload_bytes']:>4}"


def check_load(rows):
    print("\n[1] Throughput 是否高於總輸入")
    over_nominal = [r for r in rows if num(r, "throughput_mbps") > num(r, "offered_load_mbps")]
    for r in over_nominal:
        t, nominal, actual = (num(r, k) for k in
                              ("throughput_mbps", "offered_load_mbps", "generated_load_mbps"))
        print(f"  {label(r)}: 比名目值高 {(t / nominal - 1) * 100:.2f}%，"
              f"比實際產生量 {'高' if t > actual else '低'} {abs(t / actual - 1) * 100:.3f}%")
    print(f"  高於名目值的情境數：{len(over_nominal)}")


def check_ci(rows):
    print("\n[2] 信賴區間（半寬 / 平均值）")
    for metric, limit in (("throughput_mbps", 0.01), ("collision_probability", 0.05),
                          ("avg_delay_ms", 0.10)):
        relative = [(num(r, f"{metric}_ci95") / num(r, metric), r) for r in rows
                    if num(r, metric) > 0]
        worst, row = max(relative, key=lambda item: item[0])
        print(f"  {metric}: 最大 {worst * 100:.2f}%（{label(row)}）")
        for value, r in relative:
            if value > limit:
                print(f"    超過 {limit:.0%}: {label(r)} = {value * 100:.2f}%")


def check_curves(rows):
    print("\n[3] λ 增加時 Throughput 是否下降（超過兩點信賴區間之和）")
    found = 0
    for a, b in zip(rows, rows[1:]):
        if (a["sta"], a["rts"]) != (b["sta"], b["rts"]):
            continue
        drop = num(a, "throughput_mbps") - num(b, "throughput_mbps")
        if drop > num(a, "throughput_mbps_ci95") + num(b, "throughput_mbps_ci95"):
            found += 1
            print(f"  {label(a)} → λ={b['lambda']}: {num(a, 'throughput_mbps'):.3f} → "
                  f"{num(b, 'throughput_mbps'):.3f} Mbps（{-drop / num(a, 'throughput_mbps'):+.2%}）")
    print(f"  共 {found} 處")


def check_conservation(raw):
    """到達 = 送達 + 丟棄 + 佇列內數量的變化（頭尾佇列各最多 STA×100 個）。"""
    print("\n[4] 封包數守恆")
    bad = 0
    for r in raw:
        gap = (int(r["arrivals"]) - int(r["delivered"])
               - int(r["queue_drops"]) - int(r["retry_drops"]))
        bad += abs(gap) > int(r["sta"]) * Config().queue_limit
    print(f"  {len(raw)} 次模擬中不守恆的次數：{bad}")


def check_against_validation(raw):
    """λ=2000、L=1500 的結果應和理論比對時逐一相同（同程式、同種子）。"""
    print("\n[5] 和 results/validation_runs.csv 重疊的部分是否一致")
    old = {(r["sta"], r["rts"], r["seed"]): r["throughput_mbps"]
           for r in read("validation_runs.csv") if r["mode"] == "freeze"}
    same = [old[(r["sta"], r["rts"], r["seed"])] == r["throughput_mbps"] for r in raw
            if r["experiment"] == "length_sweep" and r["payload_bytes"] == "1500"]
    print(f"  比對 {len(same)} 筆，不同 {same.count(False)} 筆")


def measured_breakeven(length_rows):
    """模擬結果：逐一列出各長度的 RTS 開減關，看正負號在哪裡改變。"""
    print("\n[7] 模擬的 RTS 開 − 關 (Mbps，95% CI)")
    for r in length_rows:
        if r["rts"] == "on":
            gain, ci = num(r, "rts_gain_mbps"), num(r, "rts_gain_mbps_ci95")
            verdict = "開較高" if gain > ci else "關較高" if gain < -ci else "分不出"
            print(f"  STA={r['sta']:>2} L={r['payload_bytes']:>4}: {gain:+.3f} ± {ci:.3f}  {verdict}")


def rts_breakeven():
    """Bianchi 理論：RTS/CTS 開的飽和 Throughput 從多長的 payload 起高於關。"""
    print("\n[6] RTS/CTS 划算的最短 payload（Bianchi 理論，逐 byte 搜尋）")
    for n in (5, 20):
        for length in range(100, 20001):
            cfg = replace(Config(), payload_bytes=length)
            if (saturation(n, True, cfg)["throughput_mbps"]
                    > saturation(n, False, cfg)["throughput_mbps"]):
                t_off = exchange_times_us(cfg, False)[1]
                print(f"  STA={n:>2}: L ≥ {length} bytes（DATA 碰撞占用 {t_off} μs）")
                break


def main():
    raw, rate_rows = read("raw.csv"), read("summary.csv")
    length_rows = read("length_sweep.csv")
    check_load(rate_rows + length_rows)
    check_ci(rate_rows + length_rows)
    check_curves(rate_rows)
    check_conservation(raw)
    check_against_validation(raw)
    rts_breakeven()
    measured_breakeven(length_rows)


if __name__ == "__main__":
    main()
