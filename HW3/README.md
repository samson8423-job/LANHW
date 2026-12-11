# 作業三｜IEEE 802.11n 上行網路效能異常診斷

本作業使用 ns-3.46.1 模擬兩台 STA 向同一台 AP 傳送 UDP 封包，探討負載增加時的延遲跳升，並比較 RTS/CTS 與最小競爭視窗（CWmin）對吞吐量、延遲及封包交付率的影響。

## 實驗資料

| 檔案或目錄 | 用途 |
|---|---|
| [RESULTS.md](RESULTS.md) | 各條件的平均值、樣本標準差與配對比較 |
| [run_results.csv](run_results.csv) | 50 筆逐次量測，附 Experiment ID 與原始檔路徑 |
| [results/](results/) | 各 Run 的整體數據、STA 明細與實驗設定 |

## 執行條件

Windows 11／WSL 2／Ubuntu 24.04.5 LTS，Network Simulator 1.0.0（ns-3.46.1）。固定 Seed 30911、UDP payload 1500 bytes，每種條件使用 Run 1–5，量測區間為第 5 秒至第 60 秒，共 10 種條件、50 次模擬。

## 主要結果

- **負載轉折**：關閉 RTS/CTS、CWmin 15 時，10、11、12 Mbps 的平均延遲分別為 38.13、114.79、403.47 ms。
- **高負載改善**：12 Mbps 開啟 RTS/CTS 後，平均延遲降至 10.95 ms，PDR 從 90.19% 升至 99.81%。單獨將 CWmin 加大至 63，平均延遲則升至 482.75 ms。
- **低負載取捨**：0.5 Mbps 開啟 RTS/CTS 後，五次合計多交付 4 個封包，但五次 AP 媒介佔時均增加。

核對單筆結果時，可依 run_results.csv 的 source_summary 欄找到對應的原始 summary.csv。