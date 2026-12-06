"""MAE, RMSE, MAPE và baseline persistence."""
import numpy as np

def mae(y, yhat):
    y, yhat = np.asarray(y, float), np.asarray(yhat, float)
    return float(np.mean(np.abs(y - yhat)))

def rmse(y, yhat):
    y, yhat = np.asarray(y, float), np.asarray(yhat, float)
    return float(np.sqrt(np.mean((y - yhat) ** 2)))

def mape(y, yhat, eps: float = 1.0):
    """MAPE (%) với mẫu số chặn dưới eps (µg/m3) để tránh chia cho ~0 khi PM2.5 rất thấp."""
    y, yhat = np.asarray(y, float), np.asarray(yhat, float)
    return float(np.mean(np.abs(y - yhat) / np.maximum(np.abs(y), eps)) * 100)

def persistence_forecast(series, horizon: int):
    """Baseline y_hat[t+h] = y[t]; trả về (y_true, y_hat) căn chỉnh."""
    s = np.asarray(series, float)
    return s[horizon:], s[:-horizon]

def report(y, yhat) -> dict:
    return {"MAE": mae(y, yhat), "RMSE": rmse(y, yhat), "MAPE_%": mape(y, yhat)}
