"""模擬參數（數值與理由見 SPEC.md (b)）。時間單位一律是 μs。"""

from dataclasses import dataclass


@dataclass(frozen=True)
class Config:
    # 時序（5 GHz、20 MHz OFDM）
    slot_us: int = 9
    sifs_us: int = 16
    difs_us: int = 34
    symbol_us: int = 4              # 800 ns GI 的 OFDM symbol
    plcp_data_us: int = 36          # HT-mixed，1 個空間串流
    plcp_control_us: int = 20       # legacy

    # 每個 OFDM symbol 的 data bits
    ndbps_data: int = 260           # MCS 7，65 Mbps
    ndbps_control: int = 96         # 24 Mbps
    service_bits: int = 16
    tail_bits: int = 6

    # 訊框長度 (bytes)
    payload_bytes: int = 1500
    mac_overhead_bytes: int = 38    # MAC header + FCS + LLC/SNAP
    ack_bytes: int = 14
    rts_bytes: int = 20
    cts_bytes: int = 14

    # Backoff 與佇列
    cw_min: int = 15
    cw_max: int = 1023
    retry_limit: int = 7            # 最多重傳次數，加上首次共傳 8 次
    queue_limit: int = 100          # 包含正在傳送的封包

    # 模擬時間（秒）
    warmup_s: float = 1.0
    duration_s: float = 10.0        # 暖機後的統計時間
