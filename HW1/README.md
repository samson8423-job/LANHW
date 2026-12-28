# 作業一｜IEEE 802.11n 不同負載與競爭程度下的 Throughput

本作業以 Python 撰寫 802.11 DCF 模擬器，觀察 STA 數量、每個 STA 的 Arrival Rate（λ）和 RTS/CTS 如何影響 Throughput，並以 Bianchi 飽和模型驗證模擬器。

## 主要結果

![Throughput 對 Arrival Rate](figures/fig1_throughput.png)

作業指定的八組條件，封包長度 1500 bytes，數值為 10 個種子的平均 ± 95% 信賴區間：

| STA | λ (packets/s/STA) | 總輸入負載 (Mbps) | RTS/CTS 關 (Mbps) | RTS/CTS 開 (Mbps) |
|---:|---:|---:|---:|---:|
| 5 | 200 | 12 | 12.08 ± 0.10 | 12.08 ± 0.10 |
| 5 | 800 | 48 | 30.88 ± 0.04 | 27.15 ± 0.02 |
| 20 | 200 | 48 | 26.71 ± 0.04 | 26.17 ± 0.02 |
| 20 | 800 | 192 | 26.76 ± 0.04 | 26.16 ± 0.02 |

- **負載**：STA = 5 時，λ 由 200 增加到 800，Throughput 上升到飽和容量後停住。STA = 20 在 λ = 200 時已經飽和，再增加負載沒有明顯差異。
- **競爭**：λ = 800、RTS/CTS 關時，STA 由 5 增為 20，碰撞占用的通道時間由 13.6% 增為 26.6%，Throughput 由 30.88 降為 26.76 Mbps。
- **RTS/CTS**：每次成功多花 88 μs，每次碰撞省下 200 μs，平均每次成功要伴隨超過 0.44 次碰撞才划算。模擬中只有 0.173 次（STA = 5）和 0.390 次（STA = 20），所以三組飽和條件開啟後 Throughput 都降低。
- **封包長度**：STA = 20 且飽和時，封包約長於 1700 bytes，RTS/CTS 才開始划算。

## 檔案

| 路徑 | 用途 |
|---|---|
| `src/config.py` | 模擬參數 |
| `src/simulator.py` | DCF 模擬器：佇列、backoff、碰撞、重傳 |
| `src/bianchi.py` | Bianchi 飽和模型，加入重傳上限 |
| `src/validate.py` | 模擬與理論比對，並畫出驗證圖 |
| `src/run_experiments.py` | 正式實驗：λ 掃描和封包長度 |
| `src/check_results.py` | 檢查實驗結果是否合理 |
| `src/plot.py` | 由 CSV 畫出圖 1 到圖 5 |
| `tests/` | 單元測試，共 18 個 |
| `figures/` | 實驗圖片 |

## 執行方式

需要 Python 3 和 Matplotlib，實測環境是 Windows 11、Python 3.11.4、Matplotlib 3.11.2。圖中的中文使用微軟正黑體，其他系統要先安裝，或修改 `src/plot.py` 的字型設定。

在 `HW1` 資料夾依序執行：

```powershell
pip install matplotlib
python -m unittest discover -s tests    # 單元測試
python src/validate.py                  # 和 Bianchi 理論比對
python src/run_experiments.py           # 正式實驗，共 720 次模擬
python src/check_results.py             # 檢查結果
python src/plot.py                      # 畫圖
```

在 6 核心的電腦上，全部跑完約 2 分鐘。repo 沒有附 CSV，執行後會產生在 `results/`。亂數種子固定為 1 到 10，重跑會得到相同結果。

只跑單一條件：

```powershell
python src/simulator.py --sta 20 --rate 800 --rts --seed 1
```

## 模擬設定

| 參數 | 數值 |
|---|---|
| Channel Bandwidth | 20 MHz |
| Slot / SIFS / DIFS | 9 / 16 / 34 μs |
| PLCP Length | DATA 36 μs、控制訊框 20 μs |
| MCS | MCS 7（65 Mbps），控制訊框 24 Mbps |
| CWmin / CWmax | 15 / 1023 |
| 重傳上限 | 7 次 |
| Data Length | 1500 bytes |
| 佇列上限 | 每個 STA 100 個封包 |
| 模擬時間 | 暖機 1 秒，統計 10 秒 |

封包依 Poisson process 到達，所有 STA 上行傳給同一個 AP。

## 理論驗證

在 λ = 2000 的飽和條件下，和 Bianchi 模型相比，Throughput 誤差最大約 1.6%，碰撞機率誤差最大約 4.4%。差距主要來自 backoff 的倒數方式：模擬器在通道忙碌時暫停倒數，Bianchi 模型則把一次忙碌算成一個 slot，backoff 也減 1。模擬器暫時改用理論的倒數方式後，兩項誤差降為約 0.5% 和 1.1%。

![模擬與 Bianchi 理論比較](figures/validation.png)

## 模型限制

- 所有 STA 彼此聽得到，沒有 hidden node，因此沒有計入 RTS/CTS 避免 hidden node 碰撞的好處。
- 沒有使用 frame aggregation，Throughput 的絕對數值不能代表實際的 802.11n 網路。
- 通道沒有誤碼，傳送失敗只來自碰撞。
- 飽和後的平均延遲主要由佇列上限決定，換一個上限就會改變。

## 參考文獻

G. Bianchi, "Performance analysis of the IEEE 802.11 distributed coordination function," *IEEE Journal on Selected Areas in Communications*, vol. 18, no. 3, pp. 535–547, Mar. 2000.
