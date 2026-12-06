"""US EPA AQI cho PM2.5, breakpoint hiệu lực từ 06/05/2024 (EPA-454/B-24-002). Dùng để đối chiếu quốc tế.
PM2.5 được cắt (truncate) về 0.1 µg/m3 trước khi tra bảng."""
import math
PM25_BP = [(0.0, 9.0, 0, 50), (9.1, 35.4, 51, 100), (35.5, 55.4, 101, 150),
           (55.5, 125.4, 151, 200), (125.5, 225.4, 201, 300), (225.5, 325.4, 301, 500)]

def pm25_aqi(conc: float) -> int:
    c = math.floor(conc * 10 + 1e-9) / 10
    if c > PM25_BP[-1][1]:
        return 500
    for c_lo, c_hi, i_lo, i_hi in PM25_BP:
        if c_lo <= c <= c_hi:
            return int(math.floor((i_hi - i_lo) / (c_hi - c_lo) * (c - c_lo) + i_lo + 0.5))
    return 0
