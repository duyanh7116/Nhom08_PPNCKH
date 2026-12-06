// ESP32 + PMS5003 (UART2) + DHT22 -> MQTT. CHƯA kiểm thử trên phần cứng trong phiên soạn tài liệu.
// Thư viện: PubSubClient, ArduinoJson, DHT sensor library. Đặt thông tin Wi-Fi/MQTT trong secrets.h (KHÔNG commit).
#include <WiFi.h>
#include <PubSubClient.h>
#include <ArduinoJson.h>
#include <DHT.h>
#include <time.h>
#include "secrets.h"   // WIFI_SSID, WIFI_PASS, MQTT_HOST, MQTT_PORT, DEVICE_ID

#define PMS_RX 16
#define PMS_TX 17
#define DHT_PIN 4
const uint32_t SAMPLE_MS = 30000;      // 30 s (xem phân tích lấy mẫu trong bài báo)
WiFiClient net; PubSubClient mqtt(net); DHT dht(DHT_PIN, DHT22);
uint32_t lastSample = 0;

bool readPMS(uint16_t &pm25, uint16_t &pm10) {   // khung 32 byte: 0x42 0x4D ... (giá trị khí quyển: byte 12-15)
  while (Serial2.available() >= 32) {
    if (Serial2.read() != 0x42) continue;
    if (Serial2.peek() != 0x4D) continue;
    uint8_t buf[32]; buf[0] = 0x42;
    if (Serial2.readBytes(buf + 1, 31) != 31) return false;
    uint16_t sum = 0; for (int i = 0; i < 30; i++) sum += buf[i];
    if (sum != ((buf[30] << 8) | buf[31])) continue;       // kiểm tra checksum
    pm25 = (buf[12] << 8) | buf[13]; pm10 = (buf[14] << 8) | buf[15];
    return true;
  }
  return false;
}
void ensureConn() {
  if (WiFi.status() != WL_CONNECTED) { WiFi.begin(WIFI_SSID, WIFI_PASS); while (WiFi.status() != WL_CONNECTED) delay(500); }
  while (!mqtt.connected()) { if (!mqtt.connect(DEVICE_ID)) delay(2000); }
}
void setup() {
  Serial.begin(115200); Serial2.begin(9600, SERIAL_8N1, PMS_RX, PMS_TX); dht.begin();
  WiFi.begin(WIFI_SSID, WIFI_PASS); mqtt.setServer(MQTT_HOST, MQTT_PORT);
  configTime(0, 0, "pool.ntp.org");        // đồng bộ giờ NTP để gán nhãn thời gian
}
void loop() {
  ensureConn(); mqtt.loop();
  if (millis() - lastSample < SAMPLE_MS) return;
  lastSample = millis();
  uint16_t pm25, pm10;
  if (!readPMS(pm25, pm10)) return;
  StaticJsonDocument<256> doc;
  doc["device_id"] = DEVICE_ID; doc["ts"] = (double)time(nullptr);
  doc["pm25"] = pm25; doc["pm10"] = pm10;
  float t = dht.readTemperature(), h = dht.readHumidity();
  if (!isnan(t)) doc["temp"] = t; if (!isnan(h)) doc["rh"] = h;
  char out[256]; size_t n = serializeJson(doc, out);
  mqtt.publish("aqm/v1/" DEVICE_ID "/telemetry", (const uint8_t*)out, n, false);
}
