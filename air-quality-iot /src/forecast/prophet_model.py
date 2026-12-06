"""Prophet (Taylor & Letham, 2018). CHƯA chạy thử trong phiên soạn tài liệu (không có thư viện prophet)."""
import pandas as pd

def fit_predict(train: pd.DataFrame, horizon_hours: int = 24, regressors=("temp", "rh")):
    """train: cột 'ds' (theo giờ), 'y' (PM2.5) và regressor. Regressor ngoại sinh cần giá trị tương lai:
    dưới đây dùng GIẢ ĐỊNH đơn giản (trung bình 24h gần nhất); thay bằng dự báo thời tiết nếu có."""
    from prophet import Prophet
    m = Prophet(daily_seasonality=True, weekly_seasonality=True, yearly_seasonality=False,
                changepoint_prior_scale=0.05, interval_width=0.8)
    for r in regressors:
        if r in train:
            m.add_regressor(r)
    m.fit(train)
    future = m.make_future_dataframe(periods=horizon_hours, freq="h")
    for r in regressors:
        if r in train:
            future[r] = train[r].iloc[-24:].mean()
    return m.predict(future)[["ds", "yhat", "yhat_lower", "yhat_upper"]]
