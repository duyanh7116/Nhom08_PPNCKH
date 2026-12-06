"""VN_AQI theo Quyết định 1459/QĐ-TCMT (12/11/2019) của Tổng cục Môi trường.

Bảng BP_i lấy từ Bảng 2 của Quyết định (đơn vị µg/m3).
Chỉ số tổng hợp = max(AQI_x); PM2.5/PM10 dùng giá trị NowCast 12 giờ.
"""
from __future__ import annotations
from typing import Dict, Optional, Sequence

I_LEVELS = [0, 50, 100, 150, 200, 300, 400, 500]
BP: Dict[str, Sequence[float]] = {
    "pm25": [0, 25, 50, 80, 150, 250, 350, 500],
    "pm10": [0, 50, 150, 250, 350, 420, 500, 600],
    "no2":  [0, 100, 200, 700, 1200, 2350, 3100, 3850],
    "so2":  [0, 125, 350, 550, 800, 1600, 2100, 2630],
    "co":   [0, 10000, 30000, 45000, 60000, 90000, 120000, 150000],
}
CATEGORIES = [  # (AQI_max, nhãn, RGB theo Bảng 1 của Quyết định)
    (50, "Tốt", (0, 228, 0)), (100, "Trung bình", (255, 255, 0)),
    (150, "Kém", (255, 126, 0)), (200, "Xấu", (255, 0, 0)),
    (300, "Rất xấu", (143, 63, 151)), (500, "Nguy hại", (126, 0, 35)),
]


def round_half_up(x: float) -> int:
    """Làm tròn nửa lên, có epsilon để tránh sai số nhị phân (109.4999999 -> 109)."""
    return int(x + 0.5 + 1e-9)


def sub_index(param: str, conc: Optional[float]) -> Optional[int]:
    """AQI thành phần theo Công thức 1/2 của Quyết định."""
    if conc is None or conc < 0:
        return None
    bp = BP[param]
    if conc >= bp[-1]:
        return 500
    for i in range(len(bp) - 1):
        if bp[i] <= conc < bp[i + 1]:
            slope = (I_LEVELS[i + 1] - I_LEVELS[i]) / (bp[i + 1] - bp[i])
            return round_half_up(slope * (conc - bp[i]) + I_LEVELS[i])
    return None


def nowcast(hourly_newest_first: Sequence[Optional[float]]) -> Optional[float]:
    """NowCast từ tối đa 12 giá trị TB 1 giờ (c1 = giờ hiện tại).
    w* = cmin/cmax; w = 0.5 nếu w* <= 0.5, ngược lại w = w*; cần >=2 trong 3 giá trị c1..c3."""
    c = list(hourly_newest_first[:12])
    if sum(v is not None for v in c[:3]) < 2:
        return None
    valid = [v for v in c if v is not None]
    cmax, cmin = max(valid), min(valid)
    w_star = (cmin / cmax) if cmax > 0 else 1.0
    w = 0.5 if w_star <= 0.5 else w_star
    num = den = 0.0
    for i, v in enumerate(c):
        if v is None:
            continue
        num += (w ** i) * v
        den += w ** i
    return num / den


def category(aqi: int):
    for upper, label, rgb in CATEGORIES:
        if aqi <= upper:
            return label, rgb
    return CATEGORIES[-1][1], CATEGORIES[-1][2]


def hourly_aqi(pm25_hist=None, pm10_hist=None, no2=None, co=None, so2=None) -> Optional[dict]:
    """AQI giờ tổng hợp. *_hist: danh sách TB-1h, mới nhất đứng đầu."""
    parts: Dict[str, int] = {}
    for name, hist in (("pm25", pm25_hist), ("pm10", pm10_hist)):
        if hist:
            nc = nowcast(hist)
            if nc is not None:
                parts[name] = sub_index(name, nc)
    for name, val in (("no2", no2), ("co", co), ("so2", so2)):
        if val is not None:
            parts[name] = sub_index(name, val)
    if not any(k in parts for k in ("pm25", "pm10")):   # Quyết định: bắt buộc có PM10 hoặc PM2.5
        return None
    dominant = max(parts, key=lambda k: parts[k])
    label, rgb = category(parts[dominant])
    return {"aqi": parts[dominant], "dominant": dominant, "parts": parts, "category": label, "rgb": rgb}


def daily_pm25_aqi(mean_24h: float) -> int:
    return sub_index("pm25", mean_24h)
