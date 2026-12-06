"""Subscriber MQTT: nhận JSON -> kiểm tra -> làm sạch nhanh -> tính VN_AQI -> lưu -> cảnh báo.
Topic: aqm/v1/<device_id>/telemetry ; payload: {"device_id","ts","pm25","pm10","temp","rh"}.
Cần: pip install paho-mqtt>=2.0 (CHƯA kiểm thử với broker thật trong phiên soạn tài liệu)."""
import json, logging, os, time
from collections import defaultdict, deque
from src.alerts.notifier import format_message, send_email, send_telegram
from src.alerts.rules import AlertEngine
from src.aqi.vn_aqi import hourly_aqi, sub_index
from src.pipeline.preprocess import PM_RANGE, RH_UNRELIABLE
from src.storage.db import DB

log = logging.getLogger("consumer")
REQUIRED = ("device_id", "ts", "pm25")


class Processor:
    """Lõi xử lý độc lập với MQTT để kiểm thử được."""
    def __init__(self, db: DB, engine: AlertEngine, notify=True):
        self.db, self.engine, self.notify = db, engine, notify
        self.hour_buf = defaultdict(lambda: defaultdict(list))   # device -> hour_idx -> [pm25...]
        self.last_seen = {}

    def handle(self, msg: dict):
        if any(k not in msg for k in REQUIRED):
            raise ValueError("payload thiếu trường bắt buộc")
        d, ts, pm25 = msg["device_id"], float(msg["ts"]), float(msg["pm25"])
        flag, clean = "ok", pm25
        if not (PM_RANGE[0] <= pm25 <= PM_RANGE[1]):
            flag, clean = "out_of_range", None
        elif msg.get("rh") is not None and float(msg["rh"]) > RH_UNRELIABLE:
            flag, clean = "high_rh", None
        if clean is not None:
            self.hour_buf[d][int(ts // 3600)].append(clean)
        self.last_seen[d] = ts
        hist = self._hourly_hist(d, int(ts // 3600))
        res = hourly_aqi(pm25_hist=hist)
        aqi = res["aqi"] if res else None
        if aqi is None and hist[0] is not None:
            # Khởi động chưa đủ lịch sử NowCast: dùng AQI tạm thời từ trung bình giờ hiện tại
            # (lệch khỏi Quyết định 1459; chỉ hiển thị khi chưa đủ dữ liệu NowCast).
            aqi = sub_index("pm25", hist[0])
        self.db.insert_reading({"device_id": d, "ts": ts, "pm25": pm25, "pm10": msg.get("pm10"),
                                "temp": msg.get("temp"), "rh": msg.get("rh"),
                                "pm25_clean": clean, "flag": flag, "aqi_vn": aqi})
        events = self.engine.on_reading(d, ts, aqi) if aqi is not None else []
        for ev in events:
            self.db.add_alert(ev)
            if self.notify:
                txt = format_message(ev)
                try: send_telegram(txt); send_email("Cảnh báo chất lượng không khí", txt)
                except Exception as e: log.warning("gửi cảnh báo lỗi: %s", e)
        return aqi, events

    def _hourly_hist(self, d, cur_hour):
        out = []
        for h in range(cur_hour, cur_hour - 12, -1):
            v = self.hour_buf[d].get(h)
            out.append(sum(v) / len(v) if v else None)
        return out


def run():
    import paho.mqtt.client as mqtt
    proc = Processor(DB(os.getenv("DB_PATH", "data/air.db")), AlertEngine())
    cli = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    if os.getenv("MQTT_USER"):
        cli.username_pw_set(os.getenv("MQTT_USER"), os.getenv("MQTT_PASS"))
    def on_connect(c, u, f, rc, props=None):
        c.subscribe("aqm/v1/+/telemetry", qos=1)
    def on_message(c, u, m):
        try: proc.handle(json.loads(m.payload))
        except Exception as e: log.warning("bỏ qua bản tin lỗi: %s", e)
    cli.on_connect, cli.on_message = on_connect, on_message
    cli.connect(os.getenv("MQTT_HOST", "localhost"), int(os.getenv("MQTT_PORT", "1883")), keepalive=60)
    cli.loop_forever()

if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO); run()
