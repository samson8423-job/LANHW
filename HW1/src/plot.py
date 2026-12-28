"""只從 results/ 的 CSV 讀資料畫圖，輸出 300 dpi PNG 到 figures/。

在 HW1 資料夾執行：python src/plot.py
圖的寬度約等於 16:9 投影片寬度，貼進去不太需要縮放，字才看得清楚。
黑白列印時靠「線型、標記、紋路、深淺」分辨，不只靠顏色。
"""

import csv
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt                     # noqa: E402
from matplotlib.lines import Line2D                 # noqa: E402
from matplotlib.patches import Patch                # noqa: E402
from matplotlib.ticker import FixedLocator, FuncFormatter, NullFormatter  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent
RESULTS = ROOT / "results"
FIGURES = ROOT / "figures"

INK, MUTED, GRID, LOAD = "#111111", "#4a4946", "#dddcd7", "#77766f"
# RTS 關：深藍、實線、實心圓、實心長條；RTS 開：淺橘、虛線、空心方塊、斜線長條
STYLE = {
    "off": dict(color="#1f5a9e", linestyle="-", marker="o", markersize=10,
                markerfacecolor="#1f5a9e"),
    "on": dict(color="#ee8a2b", linestyle=(0, (5, 2.5)), marker="s", markersize=7,
               markerfacecolor="white"),
}
BAR = {"off": dict(facecolor="#1f5a9e", edgecolor=INK, linewidth=0.8),
       "on": dict(facecolor="#ee8a2b", edgecolor=INK, linewidth=0.8, hatch="///")}
NAME = {"off": "RTS/CTS 關", "on": "RTS/CTS 開"}
AIRTIME = (("airtime_success", "成功傳輸（含 RTS/CTS、ACK 等開銷）",
            dict(facecolor="#4a3aa7"), "white"),
           ("airtime_collision", "碰撞",
            dict(facecolor="#d0408a", hatch="///"), "white"),
           ("airtime_idle", "閒置（無封包或 backoff）",
            dict(facecolor="#dcdbd5"), INK))

plt.rcParams.update({
    "font.family": ["Microsoft JhengHei", "DejaVu Sans"],   # 缺字時用後者補
    "font.size": 15, "axes.titlesize": 17, "axes.labelsize": 15,
    "xtick.labelsize": 13, "ytick.labelsize": 13, "legend.fontsize": 14,
    "axes.unicode_minus": False, "text.color": INK, "axes.labelcolor": INK,
    "xtick.color": MUTED, "ytick.color": MUTED, "axes.edgecolor": MUTED,
    "axes.spines.top": False, "axes.spines.right": False,
    "axes.grid": True, "axes.grid.axis": "y", "grid.color": GRID,
    "axes.axisbelow": True, "hatch.linewidth": 1.0,
})


def read(name):
    with open(RESULTS / name, encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


def series(rows, sta, rts, x_key, y_key, scale=1.0):
    """取出一條曲線：x、y、95% CI 半寬。"""
    picked = sorted((r for r in rows if int(r["sta"]) == sta and r["rts"] == rts),
                    key=lambda r: int(r[x_key]))
    return ([int(r[x_key]) for r in picked],
            [float(r[y_key]) * scale for r in picked],
            [float(r[f"{y_key}_ci95"]) * scale for r in picked])


def curve(ax, x, y, ci, rts):
    ax.errorbar(x, y, yerr=ci, linewidth=2.4, capsize=4, markeredgewidth=1.8,
                **STYLE[rts])


def rts_handles():
    return [Line2D([], [], linewidth=2.4, markeredgewidth=1.8, label=NAME[rts],
                   **STYLE[rts]) for rts in ("off", "on")]


def save(fig, name, handles, note="", columns=None):
    """圖例和註解一律放在圖的下方，不會遮到資料。"""
    height = fig.get_figheight()
    bottom = (1.0 if note else 0.65) / height
    fig.tight_layout(rect=(0, bottom, 1, 1))
    fig.legend(handles=handles, loc="lower center", ncol=columns or len(handles),
               frameon=False, handlelength=3, bbox_to_anchor=(0.5, bottom - 0.6 / height))
    if note:
        fig.text(0.5, 0.12 / height, note, ha="center", va="bottom",
                 color=MUTED, fontsize=13)
    fig.savefig(FIGURES / name, dpi=300)
    plt.close(fig)


def fig1_throughput(rows):
    fig, axes = plt.subplots(1, 2, figsize=(13, 6.6), sharey=True)
    for ax, sta in zip(axes, (5, 20)):
        load = sorted({(int(r["lambda"]), float(r["offered_load_mbps"]))
                       for r in rows if int(r["sta"]) == sta})
        ax.plot(*zip(*load), color=LOAD, linewidth=1.8, linestyle=(0, (1.5, 1.5)))

        values = {}
        for rts in ("off", "on"):
            x, y, ci = series(rows, sta, rts, "lambda", "throughput_mbps")
            curve(ax, x, y, ci, rts)
            values[rts] = dict(zip(x, y))

        # 標出作業指定的 λ = 200、800
        for rate in (200, 800):
            ax.axvline(rate, color=MUTED, linewidth=0.9, alpha=0.45, zorder=0)
            ax.text(rate + 14, 39.6, f"λ={rate}", ha="left", va="top", fontsize=13,
                    bbox=dict(facecolor="white", edgecolor="none", pad=1.5))
            off, on = values["off"][rate], values["on"][rate]
            box = dict(boxstyle="round,pad=0.2", facecolor="white", edgecolor=GRID)
            if f"{off:.2f}" == f"{on:.2f}":
                labels = [(off, f"兩者皆 {off:.2f}", (52, -16))]
            else:
                labels = [(off, f"關 {off:.2f}", (0, 17)), (on, f"開 {on:.2f}", (0, -27))]
            for y, text, offset in labels:
                ax.annotate(text, (rate, y), xytext=offset, textcoords="offset points",
                            ha="center", fontsize=13, bbox=box, zorder=5)

        ax.set_title(f"STA = {sta}")
        ax.set_xlabel("Arrival Rate λ (packets/s/STA)")
        ax.set_xlim(60, 1040)
        ax.set_xticks(range(100, 1001, 100))
        ax.set_ylim(0, 40)
    axes[0].set_ylabel("Throughput (Mbps)")

    handles = rts_handles() + [Line2D([], [], color=LOAD, linewidth=1.8,
                                      linestyle=(0, (1.5, 1.5)), label="總輸入負載")]
    save(fig, "fig1_throughput.png", handles,
         "L = 1500 bytes，10 seeds 平均；誤差線為 95% CI（多數小於資料點）。"
         "總輸入負載超過 40 Mbps 的部分不畫。")


def fig2_eight_cases(rows):
    fig, ax = plt.subplots(figsize=(13, 6.4))
    groups = [(5, 200), (5, 800), (20, 200), (20, 800)]
    lookup = {(int(r["STA"]), int(r["λ_packets/s/STA"]), r["RTS/CTS"]): r for r in rows}
    width = 0.38
    for rts, shift in (("off", -width / 2), ("on", width / 2)):
        picked = [lookup[(sta, rate, rts)] for sta, rate in groups]
        x = [i + shift for i in range(len(groups))]
        y = [float(r["throughput_mbps"]) for r in picked]
        ax.bar(x, y, width - 0.03, **BAR[rts],
               yerr=[float(r["throughput_mbps_ci95"]) for r in picked], capsize=4)
        for xi, yi in zip(x, y):
            ax.text(xi, yi + 0.6, f"{yi:.2f}", ha="center", va="bottom", fontsize=14)

    labels = []
    for sta, rate in groups:
        r = lookup[(sta, rate, "off")]
        state = "飽和" if r["是否飽和"] == "是" else "未飽和"
        labels.append(f"STA = {sta}，λ = {rate}\n"
                      f"輸入 {float(r['總輸入負載_Mbps']):.0f} Mbps（{state}）")
    ax.set_xticks(range(len(groups)), labels, fontsize=14)
    ax.set_ylabel("Throughput (Mbps)")
    ax.set_ylim(0, 35)

    handles = [Patch(label=NAME[rts], **BAR[rts]) for rts in ("off", "on")]
    save(fig, "fig2_eight_cases.png", handles,
         "L = 1500 bytes，10 seeds 平均與 95% CI；λ 單位為 packets/s/STA。")


def fig3_airtime(rows):
    fig, ax = plt.subplots(figsize=(13, 6.8))
    groups = [(5, 200), (5, 800), (20, 200), (20, 800)]
    lookup = {(int(r["STA"]), int(r["λ_packets/s/STA"]), r["RTS/CTS"]): r for r in rows}
    ticks, labels = [], []
    for g, (sta, rate) in enumerate(groups):
        for k, rts in enumerate(("off", "on")):
            x = g * 2.5 + k
            r = lookup[(sta, rate, rts)]
            bottom = 0.0
            for key, _, style, text_color in AIRTIME:
                value = float(r[key]) * 100
                ax.bar(x, value, 0.82, bottom=bottom, edgecolor=INK, linewidth=0.8, **style)
                if value >= 4:      # 太薄的區塊放不下數字
                    box = None
                    if key == "airtime_collision":      # 蓋住斜線，數字才清楚
                        box = dict(facecolor="#d0408a", edgecolor="none", pad=0.1)
                    ax.text(x, bottom + value / 2, f"{value:.1f}%", ha="center",
                            va="center", color=text_color,
                            fontsize=13 if value >= 6 else 11.5, bbox=box)
                bottom += value
            ax.text(x, 102, f"p = {float(r['collision_probability']) * 100:.1f}%",
                    ha="center", va="bottom", fontsize=13)
            ticks.append(x)
            labels.append("RTS 關" if rts == "off" else "RTS 開")
        ax.text(g * 2.5 + 0.5, -13, f"STA = {sta}，λ = {rate}", ha="center",
                va="top", fontsize=15)

    ax.set_xticks(ticks, labels)
    ax.tick_params(axis="x", length=0)
    ax.set_ylim(0, 110)
    ax.set_yticks(range(0, 101, 20))
    ax.set_ylabel("通道時間比例 (%)")

    handles = [Patch(label=name, edgecolor=INK, **style) for _, name, style, _ in AIRTIME]
    save(fig, "fig3_airtime.png", handles,
         "p = 每次傳送嘗試的碰撞機率（和「碰撞」占用的時間比例不同）。"
         "成功與碰撞各含 DIFS；小於 4% 的區塊不標數字。")


def fig4_delay_loss(rows):
    fig, axes = plt.subplots(2, 2, figsize=(13, 7.4), sharex=True, sharey="row")
    for column, sta in enumerate((5, 20)):
        delay, drop = axes[0][column], axes[1][column]
        for rts in ("off", "on"):
            curve(delay, *series(rows, sta, rts, "lambda", "avg_delay_ms"), rts)
            curve(drop, *series(rows, sta, rts, "lambda", "queue_drop_rate", 100), rts)
        delay.set_title(f"STA = {sta}")
        delay.set_yscale("log")
        delay.set_ylim(0.1, 3000)
        delay.yaxis.set_major_formatter(FuncFormatter(lambda v, _: f"{v:g}"))
        delay.yaxis.set_minor_formatter(NullFormatter())
        delay.text(0.97, 0.06, "飽和後的延遲主要由\n佇列上限 100 個封包決定",
                   transform=delay.transAxes, ha="right", va="bottom", fontsize=13)
        drop.set_ylim(-3, 100)
        drop.set_xlabel("Arrival Rate λ (packets/s/STA)")
        drop.set_xticks(range(100, 1001, 100))
    axes[0][0].set_ylabel("平均延遲 (ms，對數座標)")
    axes[1][0].set_ylabel("佇列丟包率 (%)")

    worst_retry = max(float(r["retry_drop_rate"]) for r in rows) * 100
    save(fig, "fig4_delay_loss.png", rts_handles(),
         f"L = 1500 bytes，10 seeds 平均與 95% CI。重傳丟包率（最高 {worst_retry:.2f}%）"
         "的分母是到達封包數，隨 λ 改變，故不畫出比較。")


def fig5_length(rows):
    fig, axes = plt.subplots(2, 2, figsize=(13, 7.4), sharex=True, sharey="row",
                             gridspec_kw=dict(height_ratios=(1.5, 1)))
    ticks = (500, 1000, 1500, 2000, 2296)
    for column, sta in enumerate((5, 20)):
        top, bottom = axes[0][column], axes[1][column]
        for rts in ("off", "on"):
            curve(top, *series(rows, sta, rts, "payload_bytes", "throughput_mbps"), rts)

        picked = sorted((r for r in rows if int(r["sta"]) == sta and r["rts"] == "on"),
                        key=lambda r: int(r["payload_bytes"]))
        length = [int(r["payload_bytes"]) for r in picked]
        gain = [float(r["rts_gain_mbps"]) for r in picked]
        ci = [float(r["rts_gain_mbps_ci95"]) for r in picked]
        bottom.axhline(0, color=INK, linewidth=1.2)
        bottom.errorbar(length, gain, yerr=ci, color=INK, marker="D", markersize=6,
                        linewidth=2, capsize=4)

        # 轉折區間：最後一個「關明顯較高」到第一個「開明顯較高」
        better = [l for l, g, c in zip(length, gain, ci) if g > c]
        if better:
            first_on = min(better)
            last_off = max(l for l, g, c in zip(length, gain, ci) if g < -c and l < first_on)
            for ax in (top, bottom):
                ax.axvspan(last_off, first_on, color=GRID, alpha=0.8, zorder=0)
            unclear = [f"{l}" for l in length if last_off < l < first_on]
            lines = [f"{last_off} 以下：RTS/CTS 關較高"]
            if unclear:
                lines.append(f"{'、'.join(unclear)}：差距在 95% CI 內")
            lines.append(f"{first_on} 以上：RTS/CTS 開較高")
            text = "\n".join(lines)
        else:
            text = "所有長度都是\nRTS/CTS 關較高"
        bottom.text(0.03, 0.95, text, transform=bottom.transAxes, va="top", fontsize=13,
                    zorder=5, bbox=dict(facecolor="white", edgecolor=GRID, pad=4))

        top.set_title(f"STA = {sta}")
        top.set_ylim(0, 40)
        bottom.set_ylim(-5, 3.6)
        bottom.set_xlabel("封包長度 L (bytes，payload)")
        bottom.set_xticks(ticks)
        bottom.xaxis.set_minor_locator(FixedLocator((1600, 1700, 1800)))
    axes[0][0].set_ylabel("飽和 Throughput (Mbps)")
    axes[1][0].set_ylabel("開 − 關 (Mbps)")

    save(fig, "fig5_length.png", rts_handles(),
         "λ = 2000（飽和），10 seeds 與 95% CI；下排為同 seed 相減，大於 0 表示 RTS/CTS 划算。"
         "模型沒有 hidden node。")


def main():
    FIGURES.mkdir(exist_ok=True)
    summary, eight = read("summary.csv"), read("eight_cases.csv")
    fig1_throughput(summary)
    fig2_eight_cases(eight)
    fig3_airtime(eight)
    fig4_delay_loss(summary)
    fig5_length(read("length_sweep.csv"))
    print("已輸出 5 張圖到 figures/")


if __name__ == "__main__":
    main()
