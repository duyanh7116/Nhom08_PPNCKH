"""Cảnh báo vượt ngưỡng có trễ (hysteresis), xác nhận k mẫu liên tiếp và thời gian nghỉ (cooldown) để tránh báo dồn dập;
cảnh báo sớm dựa trên dự báo; cảnh báo mất dữ liệu cảm biến."""
from __future__ import annotations
from dataclasses import dataclass, field
from typing import Dict, List, Optional

LEVELS = [(101, "Kém"), (151, "Xấu"), (201, "Rất xấu"), (301, "Nguy hại")]  # AQI tối thiểu của từng mức


def level_of(aqi: int) -> int:
    lv = 0
    for i, (th, _) in enumerate(LEVELS, start=1):
        if aqi >= th:
            lv = i
    return lv


@dataclass
class AlertState:
    level: int = 0
    streak: int = 0
    last_sent_ts: float = -1e18


@dataclass
class AlertEngine:
    confirm_k: int = 3            # số mẫu liên tiếp vượt ngưỡng mới phát cảnh báo
    clear_margin: int = 10        # AQI phải thấp hơn ngưỡng - margin mới hạ mức (hysteresis)
    cooldown_s: float = 1800.0    # không lặp lại cảnh báo cùng mức trong 30 phút
    stale_s: float = 300.0        # quá 5 phút không có dữ liệu -> cảnh báo thiết bị
    states: Dict[str, AlertState] = field(default_factory=dict)

    def on_reading(self, device_id: str, ts: float, aqi: int) -> List[dict]:
        st = self.states.setdefault(device_id, AlertState())
        target = level_of(aqi)
        events: List[dict] = []
        if target > st.level:
            st.streak += 1
            if st.streak >= self.confirm_k:
                if ts - st.last_sent_ts >= self.cooldown_s or target > st.level:
                    events.append({"type": "threshold", "device_id": device_id, "ts": ts,
                                   "level": target, "label": LEVELS[target - 1][1], "aqi": aqi})
                    st.last_sent_ts = ts
                st.level, st.streak = target, 0
        else:
            st.streak = 0
            if st.level > 0 and aqi < LEVELS[st.level - 1][0] - self.clear_margin:
                st.level = level_of(aqi)
                events.append({"type": "recovered", "device_id": device_id, "ts": ts, "aqi": aqi, "level": st.level})
        return events

    def early_warning(self, device_id: str, ts: float, forecast_aqi: List[int], threshold: int = 151) -> Optional[dict]:
        """Cảnh báo sớm nếu bất kỳ giờ nào trong khoảng dự báo >= threshold (mặc định mức 'Xấu')."""
        for h, a in enumerate(forecast_aqi, start=1):
            if a >= threshold:
                return {"type": "forecast", "device_id": device_id, "ts": ts, "in_hours": h, "aqi": a}
        return None

    def stale_devices(self, last_seen: Dict[str, float], now: float) -> List[dict]:
        return [{"type": "device_stale", "device_id": d, "ts": now, "silent_s": now - t}
                for d, t in last_seen.items() if now - t > self.stale_s]
