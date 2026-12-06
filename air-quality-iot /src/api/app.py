"""REST API (Flask). Chạy: FLASK_APP=src.api.app flask run. WebSocket: thêm Flask-SocketIO (chưa tích hợp trong bản minh hoạ)."""
import os, time
from flask import Flask, jsonify, request, send_from_directory
from src.storage.db import DB

def create_app(db_path=None):
    app = Flask(__name__, static_folder="../../dashboard", static_url_path="/dashboard")
    db = DB(db_path or os.getenv("DB_PATH", "data/air.db"))

    @app.get("/api/v1/health")
    def health(): return {"status": "ok", "ts": time.time()}

    @app.get("/api/v1/latest")
    def latest():
        r = db.latest(request.args.get("device_id"))
        return (jsonify(r), 200) if r else (jsonify({"error": "no data"}), 404)

    @app.get("/api/v1/readings")
    def readings():
        d = request.args.get("device_id")
        if not d: return jsonify({"error": "device_id required"}), 400
        end = float(request.args.get("end", time.time())); start = float(request.args.get("start", end - 86400))
        return jsonify(db.history(d, start, end))

    @app.get("/api/v1/alerts")
    def alerts(): return jsonify(db.alerts(int(request.args.get("limit", 100))))

    @app.get("/")
    def index(): return send_from_directory(app.static_folder, "index.html")
    return app
