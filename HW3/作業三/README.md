# 作業三模擬器

作業內容見 [Assignment3_Instructions.pdf](Assignment3_Instructions.pdf)。先從 `initial_results.csv` 建立診斷問題，再依課程平台公告繳交一份報告，呈現實驗前的假設與預測、實測結果，以及兩者的對照。

本作業提供已編譯的網路模擬器及其對應原始碼。

- simulator/：已編譯的模擬器，可直接執行實驗。
- Assignment3_Simulator_Source.zip：模擬器及 ns-3.46.1
  的對應原始碼、授權與建置說明。

完成作業不需要自行編譯原始碼，請直接使用
simulator/network_simulator 執行實驗。

原始碼壓縮檔僅供程式檢視、重新建置及授權所需，
不必解壓縮或修改即可完成作業。

## 執行環境

模擬器為 Linux x86-64 執行檔，課程環境使用 Ubuntu 24.04。Windows 11 請使用 WSL 2 的 Ubuntu 24.04。若已有該環境，可直接在 PowerShell 用 `wsl -d Ubuntu-24.04` 進入。第一次設定 WSL 時，於系統管理員 PowerShell 執行 `wsl --install -d Ubuntu-24.04`，並依 Windows 提示完成重啟與 Ubuntu 首次設定。校內電腦可使用課程提供的同版環境。[Microsoft WSL 安裝說明](https://learn.microsoft.com/windows/wsl/install)

請在 Ubuntu 解壓縮並進入含有此 README 的資料夾。在 Ubuntu 終端機執行以下指令。解壓縮後，請先執行以下指令設定模擬器的執行權限：

```bash
chmod +x simulator/network_simulator

./simulator/network_simulator --help
./simulator/network_simulator --version
./simulator/network_simulator --load=8 --rts=0 --packetSize=1500 --cwmin=15 --run=1 --out=results/example
```

從其他資料夾執行時，可以用模擬器的完整路徑。請保留 `simulator/` 內檔案的位置。每次使用一個新的輸出資料夾。省略 `--out` 時，預設是 `results/<experiment_id>`。含空白的路徑要加引號，例如 `--out="results/my trial"`。

| 選項 | 意義 | 預設 | 可用值 |
| --- | --- | --- | --- |
| `--load` | 兩台 STA 合計的 UDP payload offered load（Mbps） | 8 | 0.1 到 30，最多三位小數 |
| `--rts` | RTS/CTS | 0 | 0 關閉、1 啟用 |
| `--packetSize` | 每個 UDP payload 的位元組數 | 1500 | 64 到 1500 整數 |
| `--cwmin` | Best Effort 流量的最小競爭視窗 | 15 | 3、7、15、31、63、127、255、511、1023 |
| `--run` | 隨機子序列編號 | 1 | 1 到 1,000,000 |
| `--out` | 寫入結果的目錄 | 按 Experiment ID 命名 | 新目錄或空目錄 |

每個 STA 名目負載為總值的一半。兩台均從約 1 秒開始產生固定尺寸封包，使用獨立隨機相位和有限的送出時間擾動。固定 Seed 為 30911，模擬至 60 秒，統計視窗為 `[5, 60)` 秒。同設定、同 Run、同版本可重現 CSV。JSON 的 UTC 執行時間會更新。

## 輸出與指標

- `summary.csv` 每次 Run 一列，記錄整體效能、計數和公開設定。
- `per_sta_results.csv` 每個 STA 一列。STA 名目負載為 UDP payload 的注入速率。
- `experiment_metadata.json` 記錄參數、Seed、Run、模擬器與 ns-3 版本、執行時間和測量區間。

| 欄位 | 計算方式 |
| --- | --- |
| `tx_packets` | 統計視窗內由 UDP 應用端送出的封包數。 |
| `rx_packets` | 統計視窗內送出，且在同一視窗內由 AP UDP 接收的封包數。 |
| `aggregate_throughput_mbps`、`throughput_mbps` | 交付的 UDP payload bytes × 8 ÷ 55 秒 ÷ 10⁶。總值為兩台 STA 數值之和，保留小數位時會有四捨五入差異。 |
| `avg_delay_ms` | 已交付封包的應用端送出至 AP UDP 接收時間差之平均值。包含佇列等待與重傳時間。整體值按交付封包數加權。沒有交付時留空。 |
| `pdr` | `rx_packets / tx_packets`，範圍 0 到 1。沒有送出時留空。60 秒時還沒交付的封包不計入分子。 |
| `tx_data_attempts` | 統計視窗內開始發送的上行 UDP 資料 MPDU 嘗試數，包含重傳。 |
| `retransmissions` | 上述嘗試中 MAC Retry bit 為 1 的資料 MPDU 數。RTS/CTS 控制訊框與其重試另有統計定義，不列入這欄。 |
| `ap_phy_rx_failures` | AP 的上行 UDP 資料 PPDU 接收中止或解碼失敗事件數，依事件發生時間入帳。一個 UDP 封包可以對應多次嘗試。 |
| `ap_airtime_fraction` | 將 AP 本身發送與 AP 處兩台 STA 訊號的 airtime 時間區段取聯集，再除以 55 秒。一段重疊的 airtime 只算一次。包含控制與管理訊框，代表觀測位置的佔時比例。 |

應用層 PDR、資料框重傳與 PHY 事件的母體不同。比較前請確認分母及測量時點。若要用「每次資料嘗試的 AP 失敗事件數」，請寫出定義及邊界時間造成的差異。

初始資料每列對應一個 Run 的量測。圖上的點為依負載分組的 Run 平均，誤差棒為樣本標準差。資料中 `sta_1_throughput_mbps`、`sta_2_throughput_mbps` 是各 STA 的 UDP payload 吞吐量。 `output_example/` 展示三個輸出檔案的格式。
