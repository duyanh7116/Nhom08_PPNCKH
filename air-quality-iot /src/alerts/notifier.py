"""Gửi cảnh báo qua Telegram Bot API và email SMTP. Token/mật khẩu đọc từ biến môi trường, KHÔNG ghi vào mã nguồn."""
import json, os, smtplib, urllib.parse, urllib.request
from email.message import EmailMessage


def format_message(ev: dict) -> str:
    t = ev["type"]
    if t == "threshold":
        return f"[CẢNH BÁO] Thiết bị {ev['device_id']}: AQI {ev['aqi']} - mức {ev['label']}"
    if t == "forecast":
        return f"[DỰ BÁO] Thiết bị {ev['device_id']}: AQI dự kiến ≥ {ev['aqi']} sau ~{ev['in_hours']} giờ"
    if t == "device_stale":
        return f"[THIẾT BỊ] {ev['device_id']} mất dữ liệu {int(ev['silent_s'])} giây"
    return f"[THÔNG TIN] {ev['device_id']}: AQI hạ xuống {ev['aqi']}"


def send_telegram(text: str, timeout: float = 5.0) -> bool:
    token, chat = os.getenv("TELEGRAM_BOT_TOKEN"), os.getenv("TELEGRAM_CHAT_ID")
    if not token or not chat:
        return False
    data = urllib.parse.urlencode({"chat_id": chat, "text": text}).encode()
    req = urllib.request.Request(f"https://api.telegram.org/bot{token}/sendMessage", data=data)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read()).get("ok", False)


def send_email(subject: str, body: str) -> bool:
    host, user, pwd, to = (os.getenv(k) for k in ("SMTP_HOST", "SMTP_USER", "SMTP_PASS", "ALERT_EMAIL_TO"))
    if not all((host, user, pwd, to)):
        return False
    msg = EmailMessage(); msg["From"], msg["To"], msg["Subject"] = user, to, subject; msg.set_content(body)
    with smtplib.SMTP(host, int(os.getenv("SMTP_PORT", "587")), timeout=10) as s:
        s.starttls(); s.login(user, pwd); s.send_message(msg)
    return True
