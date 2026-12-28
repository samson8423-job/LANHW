"""模擬器與 Bianchi 理論的比對（飽和狀態）。

在 HW1 資料夾執行：python src/validate.py
只重畫圖（讀現有 CSV，不重跑模擬）：python src/validate.py --plot-only
輸出：
  results/validation_runs.csv       每一次模擬的原始值
  results/validation.csv            模擬（凍結 backoff）對 Bianchi
  results/validation_countdown.csv  診斷：模擬器改用 Bianchi 倒數方式後對 Bianchi
  figures/validation.png            比較圖（含誤差）
  figures/validation_slide.png      簡報用，只有理論與模擬比較
"""

import csv
import itertools
import sys
import math
import statistics
from multiprocessing import Pool
from pathlib import Path

import matplotlib.pyplot as plt
from matplotlib.lines import Line2D

from bianchi import saturation
from plot import INK, MUTED, NAME, STYLE           # 配色、標記和其他圖一致
from simulator import simulate

ROOT = Path(__file__).resolve().parent.parent
RATE = 2000                         # 每個 STA 的 λ，足以保持飽和
STA_LIST = (5, 10, 20)
SEEDS = range(1, 11)
T_95 = 2.262                        # t 分布 97.5% 分位數，自由度 9（10 個種子）
METRICS = ("throughput_mbps", "collision_probability")
# 只有模擬值，用來解釋差距
EXTRA = ("airtime_idle", "airtime_collision", "retry_drop_rate")


def run_one(job):
    n_sta, rts, seed, countdown = job
    r = simulate(n_sta, RATE, rts, seed, busy_slot_countdown=countdown)
    return {"mode": "bianchi_countdown" if countdown else "freeze",
            "sta": n_sta, "rts": "on" if rts else "off", "lambda": RATE, "seed": seed,
            **{m: r[m] for m in METRICS + EXTRA}}


def summarize(runs, mode):
    """每組取 10 個種子的平均與 95% 信賴區間半寬，再和理論比。"""
    rows = []
    for rts, n_sta in itertools.product(("off", "on"), STA_LIST):
        group = [r for r in runs
                 if (r["mode"], r["rts"], r["sta"]) == (mode, rts, n_sta)]
        theory = saturation(n_sta, rts == "on")
        row = {"sta": n_sta, "rts": rts, "lambda": RATE, "seeds": len(group)}
        for metric, name in zip(METRICS, ("throughput_mbps", "collision_prob")):
            values = [r[metric] for r in group]
            mean = statistics.mean(values)
            row[f"sim_{name}"] = mean
            row[f"sim_{name}_ci95"] = T_95 * statistics.stdev(values) / math.sqrt(len(values))
            row[f"theory_{name}"] = theory[metric]
            # 誤差百分比 = (模擬 - 理論) / 理論
            row[f"{name}_error_pct"] = (mean - theory[metric]) / theory[metric] * 100
        for metric in EXTRA:
            row[f"sim_{metric}"] = statistics.mean(r[metric] for r in group)
        rows.append(row)
    return rows


def write_csv(path, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)


def draw_compare(ax, rows, name):
    """一格比較圖：線是 Bianchi 理論，點是模擬。樣式和其他圖共用。"""
    for rts, st in STYLE.items():
        group = [r for r in rows if r["rts"] == rts]
        x = [r["sta"] for r in group]
        ax.plot(x, [r[f"theory_{name}"] for r in group], color=st["color"],
                linestyle=st["linestyle"], linewidth=2.4)
        ax.errorbar(x, [r[f"sim_{name}"] for r in group],
                    yerr=[r[f"sim_{name}_ci95"] for r in group],
                    capsize=4, markeredgewidth=1.8, **{**st, "linestyle": "none"})
    ax.set_ylim(0, 1.12 * max(r[f"theory_{name}"] for r in rows))
    ax.set_xticks(STA_LIST)
    ax.set_xlabel("STA 數量")


def compare_handles():
    """圖例：理論（線）和模擬（點）分開列，RTS 開、關各一組。"""
    handles = []
    for rts, st in STYLE.items():
        label = NAME[rts]
        handles.append(Line2D([], [], color=st["color"], linestyle=st["linestyle"],
                              linewidth=2.4, label=f"{label}：理論（線）"))
        handles.append(Line2D([], [], markeredgewidth=1.8, label=f"{label}：模擬（點）",
                              **{**st, "linestyle": "none"}))
    return handles


PANELS = (("throughput_mbps", "Throughput", "飽和 Throughput (Mbps)"),
          ("collision_prob", "碰撞機率", "碰撞機率（每次傳送嘗試）"))
OVERLAP_NOTE = "理論碰撞機率與 RTS/CTS 無關，兩條線重合"


def overlap_note(ax, size):
    ax.text(0.97, 0.05, OVERLAP_NOTE, transform=ax.transAxes, ha="right",
            color=MUTED, fontsize=size)


def plot_validation(rows, check_rows, path):
    """上排：理論對模擬。下排：誤差百分比，含診斷模式（點線）。"""
    fig, axes = plt.subplots(2, 2, figsize=(13, 9.4))
    for column, (name, title, ylabel) in enumerate(PANELS):
        top, bottom = axes[0][column], axes[1][column]
        draw_compare(top, rows, name)
        top.set_title(title)
        top.set_ylabel(ylabel)

        for rts, st in STYLE.items():
            for data, extra in ((rows, {}), (check_rows, {"linestyle": ":", "alpha": 0.6})):
                group = [r for r in data if r["rts"] == rts]
                bottom.plot([r["sta"] for r in group],
                            [r[f"{name}_error_pct"] for r in group],
                            linewidth=2.2, markeredgewidth=1.8, **{**st, **extra})
        bottom.set_title(title + (" 誤差" if title.isascii() else "誤差"))
        bottom.set_ylabel("(模擬 - 理論) / 理論 (%)")
        bottom.set_ylim(-6, 6)
        bottom.set_xticks(STA_LIST)
        bottom.set_xlabel("STA 數量")
        bottom.axhline(0, color=INK, linewidth=1)
    for limit in (-5, 5):       # Throughput 的 5% 檢查門檻
        axes[1][0].axhline(limit, color=MUTED, linewidth=1.2, linestyle="-.")
    overlap_note(axes[0][1], 13)

    # 說明全部放在圖例和註解，圖內沒有文字壓到門檻線
    handles = compare_handles() + [
        Line2D([], [], color=MUTED, linestyle=":", linewidth=2.2, label="診斷模式的誤差（點線）"),
        Line2D([], [], color=MUTED, linestyle="-.", linewidth=1.2, label="±5% 門檻")]
    height = fig.get_figheight()        # 圖下方留 1.9 吋給圖例和兩行註解
    fig.tight_layout(rect=(0, 1.9 / height, 1, 1))
    fig.legend(handles=handles, loc="lower center", ncol=3, frameon=False,
               handlelength=3, bbox_to_anchor=(0.5, 0.82 / height))
    fig.text(0.5, 0.12 / height,
             f"飽和（每 STA λ = {RATE}），10 seeds 平均與 95% CI。下排的實線／虛線是正式模擬器"
             "（凍結 backoff）；\n診斷模式是模擬器改用 Bianchi 的倒數方式，只用來確認差距來源。",
             ha="center", va="bottom", color=MUTED, fontsize=13)
    fig.savefig(path, dpi=300)
    plt.close(fig)


def plot_slide(rows, path):
    """簡報用：只放 Throughput 和碰撞機率的理論與模擬比較，字放大。"""
    large = {"font.size": 20, "axes.titlesize": 23, "axes.labelsize": 20,
             "xtick.labelsize": 18, "ytick.labelsize": 18, "legend.fontsize": 18}
    with plt.rc_context(large):
        fig, axes = plt.subplots(1, 2, figsize=(13, 6.6))
        for ax, (name, title, ylabel) in zip(axes, PANELS):
            draw_compare(ax, rows, name)
            ax.set_title(title)
            ax.set_ylabel(ylabel.replace("（每次傳送嘗試）", ""))
        overlap_note(axes[1], 15)
        fig.tight_layout(rect=(0, 0.2, 1, 1))
        fig.legend(handles=compare_handles(), loc="lower center", ncol=2, frameon=False,
                   handlelength=3, bbox_to_anchor=(0.5, 0.045))
        fig.text(0.5, 0.015, f"飽和（每 STA λ = {RATE}），10 seeds 平均與 95% CI",
                 ha="center", va="bottom", color=MUTED, fontsize=15)
        fig.savefig(path, dpi=300)
        plt.close(fig)


def read_csv(path):
    """讀回比對結果，只把畫圖要用的欄位轉成數字。"""
    with open(path, encoding="utf-8") as f:
        return [{k: v if k == "rts" else float(v) for k, v in row.items()}
                for row in csv.DictReader(f)]


def draw_figures():
    """只讀 CSV 畫圖，不重跑模擬、不改任何數據。"""
    main_rows = read_csv(ROOT / "results" / "validation.csv")
    check_rows = read_csv(ROOT / "results" / "validation_countdown.csv")
    (ROOT / "figures").mkdir(exist_ok=True)
    plot_validation(main_rows, check_rows, ROOT / "figures" / "validation.png")
    plot_slide(main_rows, ROOT / "figures" / "validation_slide.png")


def main():
    (ROOT / "results").mkdir(exist_ok=True)
    (ROOT / "figures").mkdir(exist_ok=True)

    jobs = list(itertools.product(STA_LIST, (False, True), SEEDS, (False, True)))
    with Pool() as pool:            # 各次模擬互相獨立，可以平行跑
        runs = pool.map(run_one, jobs)
    runs.sort(key=lambda r: (r["mode"] != "freeze", r["rts"], r["sta"], r["seed"]))

    write_csv(ROOT / "results" / "validation_runs.csv", runs)
    main_rows = summarize(runs, "freeze")
    check_rows = summarize(runs, "bianchi_countdown")
    write_csv(ROOT / "results" / "validation.csv", main_rows)
    write_csv(ROOT / "results" / "validation_countdown.csv", check_rows)
    draw_figures()

    for label, rows in (("模擬器（凍結）", main_rows), ("診斷（Bianchi 倒數）", check_rows)):
        print(f"\n== {label} 對 Bianchi ==")
        print("RTS STA |  S模擬 ±CI    S理論  誤差%  |  p模擬  ±CI     p理論  誤差%")
        for r in rows:
            print(f"{r['rts']:3s} {r['sta']:3d} | {r['sim_throughput_mbps']:6.3f} "
                  f"±{r['sim_throughput_mbps_ci95']:.3f} {r['theory_throughput_mbps']:6.3f} "
                  f"{r['throughput_mbps_error_pct']:+6.2f} | "
                  f"{r['sim_collision_prob']:.4f} ±{r['sim_collision_prob_ci95']:.4f} "
                  f"{r['theory_collision_prob']:.4f} {r['collision_prob_error_pct']:+6.2f}")


if __name__ == "__main__":
    if "--plot-only" in sys.argv[1:]:
        draw_figures()
    else:
        main()
