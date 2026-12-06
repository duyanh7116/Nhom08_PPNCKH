"""Lưu trữ SQLite cho phát triển/demo. Khi triển khai thực tế đề xuất TimescaleDB/InfluxDB (xem bài báo, Mục 5)."""
import sqlite3, time
from contextlib import closing

SCHEMA = """
CREATE TABLE IF NOT EXISTS readings(
  device_id TEXT NOT NULL, ts REAL NOT NULL, pm25 REAL, pm10 REAL, temp REAL, rh REAL,
  pm25_clean REAL, flag TEXT, aqi_vn INTEGER, PRIMARY KEY(device_id, ts));
CREATE INDEX IF NOT EXISTS idx_readings_ts ON readings(ts);
CREATE TABLE IF NOT EXISTS alerts(id INTEGER PRIMARY KEY AUTOINCREMENT, ts REAL, device_id TEXT, type TEXT, payload TEXT);
CREATE TABLE IF NOT EXISTS devices(device_id TEXT PRIMARY KEY, name TEXT, lat REAL, lon REAL, created REAL);
"""

class DB:
    def __init__(self, path="data/air.db"):
        self.path = path
        with closing(self._c()) as c:
            c.executescript(SCHEMA)

    def _c(self):
        c = sqlite3.connect(self.path); c.row_factory = sqlite3.Row; return c

    def insert_reading(self, r: dict):
        with closing(self._c()) as c, c:
            c.execute("INSERT OR REPLACE INTO readings VALUES(:device_id,:ts,:pm25,:pm10,:temp,:rh,:pm25_clean,:flag,:aqi_vn)", r)

    def recent_pm25(self, device_id: str, since_ts: float):
        with closing(self._c()) as c:
            return [dict(x) for x in c.execute(
                "SELECT ts, pm25_clean FROM readings WHERE device_id=? AND ts>=? ORDER BY ts", (device_id, since_ts))]

    def latest(self, device_id=None):
        q = "SELECT * FROM readings " + ("WHERE device_id=? " if device_id else "") + "ORDER BY ts DESC LIMIT 1"
        with closing(self._c()) as c:
            row = c.execute(q, (device_id,) if device_id else ()).fetchone()
            return dict(row) if row else None

    def history(self, device_id, start, end, limit=5000):
        with closing(self._c()) as c:
            return [dict(x) for x in c.execute(
                "SELECT * FROM readings WHERE device_id=? AND ts BETWEEN ? AND ? ORDER BY ts LIMIT ?",
                (device_id, start, end, limit))]

    def add_alert(self, ev: dict):
        import json
        with closing(self._c()) as c, c:
            c.execute("INSERT INTO alerts(ts,device_id,type,payload) VALUES(?,?,?,?)",
                      (ev["ts"], ev["device_id"], ev["type"], json.dumps(ev, ensure_ascii=False)))

    def alerts(self, limit=100):
        with closing(self._c()) as c:
            return [dict(x) for x in c.execute("SELECT * FROM alerts ORDER BY ts DESC LIMIT ?", (limit,))]
