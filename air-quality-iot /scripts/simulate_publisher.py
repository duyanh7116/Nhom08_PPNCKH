"""Giả lập thiết bị gửi bản tin MQTT để KIỂM THỬ ĐƯỜNG ỐNG. Dữ liệu là TỔNG HỢP (synthetic): KHÔNG dùng làm kết quả nghiên cứu."""
import json, math, random, time, argparse

def main():
    import paho.mqtt.client as mqtt
    ap = argparse.ArgumentParser(); ap.add_argument("--host", default="localhost"); ap.add_argument("--device", default="sim-01")
    ap.add_argument("--interval", type=float, default=5.0); a = ap.parse_args()
    cli = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2); cli.connect(a.host, 1883); cli.loop_start()
    while True:
        t = time.time(); base = 30 + 15 * math.sin(2 * math.pi * (t % 86400) / 86400)
        msg = {"device_id": a.device, "ts": t, "pm25": max(0, random.gauss(base, 4)), "pm10": max(0, random.gauss(base * 1.6, 6)),
               "temp": random.gauss(30, 1), "rh": random.gauss(70, 5)}
        cli.publish(f"aqm/v1/{a.device}/telemetry", json.dumps(msg), qos=1); time.sleep(a.interval)

if __name__ == "__main__":
    main()
