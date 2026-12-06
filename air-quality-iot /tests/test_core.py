import math, time, unittest, tempfile, os
import numpy as np, pandas as pd
from src.aqi.vn_aqi import nowcast, sub_index, hourly_aqi, daily_pm25_aqi, category
from src.aqi.us_aqi import pm25_aqi
from src.pipeline.preprocess import MinMaxScaler, make_windows, chronological_split, clean_readings
from src.forecast.evaluate import mae, rmse, mape, persistence_forecast
from src.alerts.rules import AlertEngine
from src.pipeline.stream_consumer import Processor
from src.storage.db import DB

# Ví dụ tính toán trong Quyết định 1459/QĐ-TCMT, Mục 2.3 (mới nhất đứng đầu)
QD_PM25_12H = [20.6, 19.6, 22.4, 20.3, 16.5, 19.0, 16.5, 19.5, 23.5, 20.5, 24.7, 26.9]

class TestVNAQI(unittest.TestCase):
    def test_nowcast_matches_decision_example(self):
        self.assertAlmostEqual(nowcast(QD_PM25_12H), 20.3, delta=0.1)
    def test_hourly_pm25_example(self):
        self.assertEqual(hourly_aqi(pm25_hist=QD_PM25_12H)["aqi"], 41)   # QĐ: AQI_PM2.5 = 41
    def test_daily_pm25_example(self):
        self.assertEqual(daily_pm25_aqi(55.7), 110)                      # QĐ: AQI ngày = 110
    def test_o3_like_linear_interp_and_edges(self):
        self.assertEqual(sub_index("pm25", 0), 0)
        self.assertEqual(sub_index("pm25", 25), 50)
        self.assertEqual(sub_index("pm25", 80), 150)
        self.assertEqual(sub_index("pm25", 600), 500)
    def test_requires_pm(self):
        self.assertIsNone(hourly_aqi(no2=100))
    def test_nowcast_needs_two_of_three(self):
        self.assertIsNone(nowcast([None, None, 10.0] + [10.0]*9))
    def test_category(self):
        self.assertEqual(category(110)[0], "Kém")

class TestUSAQI(unittest.TestCase):
    def test_breakpoints_2024(self):
        self.assertEqual(pm25_aqi(9.0), 50); self.assertEqual(pm25_aqi(35.4), 100)
        self.assertEqual(pm25_aqi(55.4), 150); self.assertEqual(pm25_aqi(125.4), 200)

class TestMetrics(unittest.TestCase):
    def test_known_values(self):
        y, p = [10, 20, 30], [12, 18, 33]
        self.assertAlmostEqual(mae(y, p), (2 + 2 + 3) / 3)
        self.assertAlmostEqual(rmse(y, p), math.sqrt((4 + 4 + 9) / 3))
        self.assertAlmostEqual(mape(y, p), (0.2 + 0.1 + 0.1) / 3 * 100)
    def test_persistence_alignment(self):
        y, yh = persistence_forecast([1, 2, 3, 4, 5], 2)
        self.assertEqual(list(y), [3, 4, 5]); self.assertEqual(list(yh), [1, 2, 3])

class TestPreprocess(unittest.TestCase):
    def test_minmax_no_leak_and_inverse(self):
        tr = np.array([[0.], [10.]]); sc = MinMaxScaler().fit(tr)
        self.assertEqual(float(sc.transform([[5.]])[0, 0]), 0.5)
        self.assertEqual(float(sc.inverse_transform(sc.transform([[7.]]))[0, 0]), 7.0)
    def test_windows_shape_and_target(self):
        arr = np.arange(20, dtype=float).reshape(10, 2)
        X, y = make_windows(arr, look_back=3, horizon=2, target_col=0)
        self.assertEqual(X.shape, (6, 3, 2)); self.assertEqual(y[0], arr[3 + 2 - 1, 0])
    def test_split_chronological(self):
        a, b, c = chronological_split(100)
        self.assertEqual((a.stop, b.stop, c.stop), (70, 85, 100))
    def test_clean_flags_range_and_humidity(self):
        idx = pd.date_range("2026-01-01", periods=200, freq="min")
        df = pd.DataFrame({"pm25": 20.0, "pm10": 30.0, "rh": 60.0}, index=idx)
        df.iloc[50, df.columns.get_loc("pm25")] = 5000      # ngoài miền đo
        df.iloc[60, df.columns.get_loc("rh")] = 95          # RH cao
        out = clean_readings(df)
        self.assertEqual(out["pm25_flag"].iloc[50], "out_of_range")
        self.assertEqual(out["pm25_flag"].iloc[60], "high_rh")
        self.assertAlmostEqual(out["pm25_clean"].iloc[50], 20.0)   # được nội suy

class TestAlerts(unittest.TestCase):
    def test_confirm_cooldown_hysteresis(self):
        e = AlertEngine(confirm_k=3, clear_margin=10, cooldown_s=100)
        evs = [e.on_reading("d", t, 160) for t in range(2)]
        self.assertTrue(all(not x for x in evs))                       # chưa đủ 3 mẫu
        self.assertEqual(e.on_reading("d", 2, 160)[0]["type"], "threshold")
        self.assertEqual(e.on_reading("d", 3, 150), [])                # 150 >= 151-10 -> chưa hạ mức
        self.assertEqual(e.on_reading("d", 4, 120)[0]["type"], "recovered")
    def test_early_warning_and_stale(self):
        e = AlertEngine()
        self.assertEqual(e.early_warning("d", 0, [90, 120, 170])["in_hours"], 3)
        self.assertIsNone(e.early_warning("d", 0, [90, 100]))
        self.assertEqual(e.stale_devices({"a": 0, "b": 1000}, 1000)[0]["device_id"], "a")

class TestProcessor(unittest.TestCase):
    def test_end_to_end_without_mqtt(self):
        with tempfile.TemporaryDirectory() as d:
            db = DB(os.path.join(d, "t.db")); p = Processor(db, AlertEngine(confirm_k=1), notify=False)
            t0 = 1_800_000_000.0
            for i in range(5):
                aqi, _ = p.handle({"device_id": "n1", "ts": t0 + i * 30, "pm25": 90.0, "pm10": 120.0, "temp": 30, "rh": 60})
            self.assertGreaterEqual(aqi, 150)   # PM2.5=90 µg/m3 -> VN_AQI ~156 theo công thức
            self.assertEqual(db.latest("n1")["flag"], "ok")
            with self.assertRaises(ValueError): p.handle({"device_id": "n1"})
            self.assertTrue(len(db.alerts()) >= 1)

if __name__ == "__main__":
    unittest.main()
