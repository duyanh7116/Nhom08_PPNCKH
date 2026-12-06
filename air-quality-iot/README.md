# Hệ thống Web/IoT giám sát và cảnh báo chất lượng môi trường thời gian thực

Mã nguồn minh hoạ đi kèm bài báo nghiên cứu của Nhóm 08. **GitHub repository: <chưa tạo — nhóm cần bổ sung URL thật>.**

## Trạng thái kiểm chứng (trung thực)
| Thành phần | Trạng thái |
|---|---|
| VN_AQI (QĐ 1459/QĐ-TCMT), NowCast, EPA AQI 2024 | Đã kiểm thử đơn vị, khớp ví dụ trong Quyết định (Nowcast ≈ 20.3 → AQI 41; PM2.5 24h 55.7 → AQI 110) |
| Tiền xử lý, MinMax, cửa sổ trượt, chỉ số MAE/RMSE/MAPE, luật cảnh báo, Processor + SQLite | Đã kiểm thử đơn vị (17 test) |
| MQTT consumer, REST API, dashboard | Viết xong, **chưa kiểm thử với broker/trình duyệt thật** |
| Firmware ESP32 | **Chưa nạp thử trên phần cứng** |
| LSTM, Prophet | **Chưa huấn luyện** (cần TensorFlow/prophet và dữ liệu thực) |

## Thực nghiệm so sánh thuật toán
```bash
# Tải bộ dữ liệu UCI (xem docs trong bài báo, Phụ lục XI) rồi:
python experiments/run_benchmark.py --csv PRSA_Data_Aotizhongxin_20130301-20170228.csv --out experiments/out
python experiments/run_benchmark.py --csv data.csv --lstm --prophet   # cần tensorflow, prophet
python experiments/run_benchmark.py --synthetic                        # CHỈ để thử script, dữ liệu giả
```
Script ghi `results.csv`, `run_info.json` và biểu đồ vào thư mục `--out`. Script đã chạy thử trên dữ liệu tổng hợp; **chưa chạy trên dữ liệu thật**; nhánh LSTM/Prophet chưa chạy.

## Cấu trúc
```
firmware/esp32_air_node/   ESP32 + PMS5003 + DHT22 -> MQTT
src/aqi/                   vn_aqi.py (chính thức), us_aqi.py (đối chiếu)
src/pipeline/              preprocess.py, stream_consumer.py (MQTT subscriber)
src/forecast/              lstm_model.py, prophet_model.py, evaluate.py
src/alerts/                rules.py (hysteresis/cooldown/early-warning), notifier.py (Telegram, Email)
src/storage/db.py          SQLite (dev) -> thay bằng TimescaleDB/InfluxDB khi triển khai
src/api/app.py             Flask REST API
dashboard/index.html       Dashboard tối giản (Chart.js)
scripts/simulate_publisher.py   Giả lập thiết bị (dữ liệu TỔNG HỢP, chỉ để thử đường ống)
tests/test_core.py
experiments/run_benchmark.py   Benchmark persistence/Ridge/RF/HGB (+LSTM, Prophet tuỳ chọn)
```

## Cài đặt và chạy
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp config/config.example.env .env      # điền thông tin; không commit .env
python -m unittest discover -s tests -v

# Broker (ví dụ Mosquitto) chạy cổng 1883, sau đó:
python -m src.pipeline.stream_consumer           # terminal 1
FLASK_APP=src.api.app flask run                  # terminal 2  -> http://127.0.0.1:5000/
python scripts/simulate_publisher.py --interval 5  # terminal 3 (dữ liệu giả lập)
```
Firmware: sao chép `secrets.example.h` thành `secrets.h`, điền Wi-Fi/MQTT, nạp bằng Arduino IDE/PlatformIO.

## Đưa lên GitHub
```bash
git init && git add . && git commit -m "Initial commit"
git branch -M main
git remote add origin https://github.com/<tai-khoan>/<ten-repo>.git   # URL do nhóm tạo
git push -u origin main
```
Lưu ý: không commit `secrets.h`, `.env`, dữ liệu thô chứa vị trí chính xác nếu chưa được phép.

## Giấy phép dữ liệu
Bộ dữ liệu công khai (UCI Beijing Multi-Site Air Quality) dùng giấy phép CC BY 4.0; cần ghi nguồn khi sử dụng.
