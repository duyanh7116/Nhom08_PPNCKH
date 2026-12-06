"""Benchmark dự báo PM2.5 theo giờ: persistence, seasonal-naive 24h, Ridge, RandomForest, HistGradientBoosting,
(tuỳ chọn) LSTM [cần tensorflow] và Prophet [cần prophet]. Chia dữ liệu theo thời gian 70/15/15.
Chạy:  python experiments/run_benchmark.py --csv path/to/data.csv --out experiments/out
Hỗ trợ: UCI Beijing PM2.5 (id 381), UCI Beijing Multi-Site (id 501, chọn --station), hoặc CSV chung có cột
datetime,pm25[,temp,rh]. Dùng --synthetic CHỈ để thử script (dữ liệu giả, KHÔNG phải kết quả nghiên cứu)."""
import argparse, os, sys, time, json
import numpy as np, pandas as pd
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from src.forecast.evaluate import mae, rmse, mape
from src.pipeline.preprocess import MinMaxScaler, chronological_split

HORIZONS = (1, 6, 12, 24)

def load(args):
    if args.synthetic:
        rng = np.random.default_rng(args.seed); n = 24 * 365 * 2
        t = pd.date_range("2020-01-01", periods=n, freq="h")
        base = 40 + 20 * np.sin(2 * np.pi * np.arange(n) / 24) + 15 * np.sin(2 * np.pi * np.arange(n) / (24 * 365))
        ar = np.zeros(n)
        for i in range(1, n): ar[i] = 0.9 * ar[i - 1] + rng.normal(0, 5)
        return pd.DataFrame({"pm25": np.clip(base + ar, 1, None), "temp": 28 + 4 * np.sin(2 * np.pi * np.arange(n) / 24),
                             "rh": 70 + rng.normal(0, 5, n)}, index=t)
    df = pd.read_csv(args.csv)
    cols = {c.lower(): c for c in df.columns}
    if {"year", "month", "day", "hour"} <= set(cols):
        idx = pd.to_datetime(df[[cols["year"], cols["month"], cols["day"], cols["hour"]]].rename(
            columns={cols["year"]: "year", cols["month"]: "month", cols["day"]: "day", cols["hour"]: "hour"}))
        if "station" in cols and args.station: df = df[df[cols["station"]] == args.station]; idx = idx[df.index]
        out = pd.DataFrame({"pm25": df[cols.get("pm2.5", cols.get("pm25"))].values}, index=idx.values)
        if "temp" in cols: out["temp"] = df[cols["temp"]].values
        if "dewp" in cols: out["dewp"] = df[cols["dewp"]].values
        if "rh" in cols: out["rh"] = df[cols["rh"]].values
        return out
    ts = cols.get("datetime", df.columns[0]); df[ts] = pd.to_datetime(df[ts]); df = df.set_index(ts)
    return df.rename(columns={cols.get("pm25", "pm25"): "pm25"})

def prepare(df):
    df = df.sort_index(); df = df[~df.index.duplicated()].asfreq("h")
    for c in df.columns: df[c] = df[c].interpolate(limit=6, limit_area="inside")
    return df

def features(df, h):
    X = pd.DataFrame(index=df.index)
    for l in range(0, 24): X[f"pm_l{l}"] = df["pm25"].shift(l)
    for c in df.columns:
        if c != "pm25": X[c] = df[c]
    X["hs"] = np.sin(2 * np.pi * df.index.hour / 24); X["hc"] = np.cos(2 * np.pi * df.index.hour / 24)
    y = df["pm25"].shift(-h)
    m = X.notna().all(axis=1) & y.notna()
    return X[m], y[m]

def run(args):
    df = prepare(load(args)); n = len(df); tr, va, te = chronological_split(n)
    rows, preds = [], {}
    from sklearn.linear_model import Ridge
    from sklearn.ensemble import RandomForestRegressor, HistGradientBoostingRegressor
    models = {"Ridge (24 độ trễ)": lambda: Ridge(alpha=1.0),
              "Random Forest": lambda: RandomForestRegressor(n_estimators=args.trees, max_depth=12, n_jobs=-1, random_state=args.seed),
              "HistGradientBoosting": lambda: HistGradientBoostingRegressor(max_iter=300, learning_rate=0.05, random_state=args.seed)}
    for h in HORIZONS:
        X, y = features(df, h); pos = df.index.get_indexer(X.index)
        mtr, mte = pos < tr.stop, pos >= va.stop
        yt = y[mte]
        def add(name, yhat, fit_s, inf_ms, ytrue=None):
            yy = yt if ytrue is None else ytrue
            rows.append({"Mô hình": name, "h": h, "MAE": mae(yy, yhat), "RMSE": rmse(yy, yhat), "MAPE_%": mape(yy, yhat),
                         "Huấn luyện (s)": fit_s, "Suy luận (ms/mẫu)": inf_ms, "n_test": len(yy)})
            preds[(name, h)] = (yy.index, yy.values, np.asarray(yhat))
        add("Persistence", X.loc[mte, "pm_l0"].values, 0.0, 0.0)
        sn = df["pm25"].shift(24 - h) if h <= 24 else None            # seasonal-naive: giá trị cùng giờ hôm qua
        add("Seasonal-naive 24h", sn.reindex(yt.index).bfill().values, 0.0, 0.0)
        for name, mk in models.items():
            m = mk(); t0 = time.perf_counter(); m.fit(X[mtr], y[mtr]); fit_s = time.perf_counter() - t0
            t0 = time.perf_counter(); yhat = m.predict(X[mte]); inf = (time.perf_counter() - t0) / max(1, mte.sum()) * 1000
            add(name, yhat, fit_s, inf)
        if args.lstm: add_lstm(df, h, tr, va, te, args, add)
    if args.prophet: run_prophet(df, tr, va, te, args, rows, preds)
    return pd.DataFrame(rows), preds, df, (tr, va, te)

def add_lstm(df, h, tr, va, te, args, add):
    try:
        import tensorflow as tf
        from src.forecast.lstm_model import build_lstm, fit
    except Exception as e:
        print("Bỏ qua LSTM:", e); return
    tf.random.set_seed(args.seed); np.random.seed(args.seed)
    cols = ["pm25"] + [c for c in df.columns if c != "pm25"]; arr = df[cols].values
    sc = MinMaxScaler().fit(arr[tr]); a = sc.transform(arr); L = 24
    idx = np.arange(L, len(a) - h + 1); X = np.stack([a[i - L:i] for i in idx]); y = a[idx + h - 1, 0]
    ok = ~(np.isnan(X).any(axis=(1, 2)) | np.isnan(y)); X, y, idx = X[ok], y[ok], idx[ok]
    mtr, mva, mte = idx < tr.stop, (idx >= tr.stop) & (idx < va.stop), idx >= va.stop
    model = build_lstm(L, X.shape[2]); t0 = time.perf_counter()
    fit(model, X[mtr], y[mtr], X[mva], y[mva], epochs=args.epochs); fit_s = time.perf_counter() - t0
    t0 = time.perf_counter(); p = model.predict(X[mte], verbose=0).ravel(); inf = (time.perf_counter() - t0) / mte.sum() * 1000
    yh = p * sc.range_[0] + sc.min_[0]; ytrue = y[mte] * sc.range_[0] + sc.min_[0]
    rows_idx = df.index[idx[mte] + h - 1]
    add("LSTM (2 lớp)", yh, fit_s, inf, ytrue=pd.Series(ytrue, index=rows_idx))

def run_prophet(df, tr, va, te, args, rows, preds):
    try:
        from prophet import Prophet
    except Exception as e:
        print("Bỏ qua Prophet:", e); return
    series = df["pm25"].dropna(); ts = df.index[va.stop]; test = series[series.index >= ts]
    origins = pd.date_range(ts, test.index[-1], freq=f"{args.prophet_step}h"); res = {h: ([], []) for h in HORIZONS}
    fit_total = 0.0
    for o in origins:
        hist = series[series.index < o].reset_index(); hist.columns = ["ds", "y"]
        t0 = time.perf_counter(); m = Prophet(daily_seasonality=True, weekly_seasonality=True, yearly_seasonality=True); m.fit(hist)
        fc = m.predict(pd.DataFrame({"ds": pd.date_range(o, periods=24, freq="h")})).set_index("ds")["yhat"]; fit_total += time.perf_counter() - t0
        for h in HORIZONS:
            t = o + pd.Timedelta(hours=h - 1)
            if t in test.index: res[h][0].append(test[t]); res[h][1].append(fc[t])
    for h in HORIZONS:
        y, p = np.array(res[h][0]), np.array(res[h][1])
        if len(y): rows.append({"Mô hình": "Prophet (refit mỗi %dh)" % args.prophet_step, "h": h, "MAE": mae(y, p), "RMSE": rmse(y, p), "MAPE_%": mape(y, p),
                                "Huấn luyện (s)": fit_total / max(1, len(origins)), "Suy luận (ms/mẫu)": float("nan"), "n_test": len(y)})

def plots(res, preds, out):
    import matplotlib; matplotlib.use("Agg"); import matplotlib.pyplot as plt
    for metric in ("MAE", "RMSE", "MAPE_%"):
        piv = res.pivot(index="h", columns="Mô hình", values=metric)
        ax = piv.plot(kind="bar", figsize=(8, 4)); ax.set_ylabel(metric); ax.set_xlabel("Tầm dự báo h (giờ)"); ax.legend(fontsize=7)
        plt.tight_layout(); plt.savefig(os.path.join(out, f"bar_{metric.replace('%','pct')}.png"), dpi=200); plt.close()
    best = res[res.h == 6].sort_values("RMSE").iloc[1 if res[res.h == 6].sort_values("RMSE").iloc[0]["Mô hình"] == "Persistence" else 0]["Mô hình"]
    for name in ("Persistence", best):
        if (name, 6) in preds:
            idx, y, p = preds[(name, 6)]; k = slice(0, 24 * 7)
            plt.figure(figsize=(8, 3)); plt.plot(idx[k], y[k], label="Thực tế"); plt.plot(idx[k], p[k], label=name, alpha=.8); plt.legend(); plt.ylabel("PM2.5")
            plt.tight_layout(); plt.savefig(os.path.join(out, "pred_%s.png" % ("persistence" if name == "Persistence" else "best")), dpi=200); plt.close()

if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--csv"); ap.add_argument("--station", default=None); ap.add_argument("--out", default="experiments/out")
    ap.add_argument("--synthetic", action="store_true"); ap.add_argument("--lstm", action="store_true"); ap.add_argument("--prophet", action="store_true")
    ap.add_argument("--epochs", type=int, default=50); ap.add_argument("--trees", type=int, default=200); ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--prophet-step", dest="prophet_step", type=int, default=48)
    a = ap.parse_args(); os.makedirs(a.out, exist_ok=True)
    if not a.synthetic and not a.csv: ap.error("cần --csv hoặc --synthetic")
    res, preds, df, sp = run(a); res.to_csv(os.path.join(a.out, "results.csv"), index=False)
    info = {"n_rows": len(df), "start": str(df.index[0]), "end": str(df.index[-1]), "synthetic": a.synthetic, "seed": a.seed,
            "train_end": str(df.index[sp[0].stop - 1]), "val_end": str(df.index[sp[1].stop - 1])}
    json.dump(info, open(os.path.join(a.out, "run_info.json"), "w"), indent=1); plots(res, preds, a.out)
    print(res.round(3).to_string(index=False)); print(info)
