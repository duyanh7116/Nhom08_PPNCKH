"""Tiền xử lý PM2.5/PM10/nhiệt độ/độ ẩm: kiểm tra miền giá trị -> loại giá trị kém tin cậy khi RH cao
-> loại ngoại lai (IQR + nhảy đột ngột) -> nội suy khoảng trống ngắn -> Min-Max (fit trên train).
Ngưỡng RH>80% và hệ số IQR 1.5 tham khảo cách làm của Parmar et al. (arXiv:2211.16497);
phải hiệu chuẩn lại cho cảm biến thực tế của nhóm."""
from __future__ import annotations
import numpy as np
import pandas as pd

PM_RANGE = (0.0, 999.0)
RH_UNRELIABLE = 80.0
MAX_INTERP_GAP = 6


def clean_readings(df: pd.DataFrame, pm_cols=("pm25", "pm10"), rh_col="rh",
                   iqr_k: float = 1.5, iqr_window: int = 288) -> pd.DataFrame:
    """df có DatetimeIndex. Trả về bản sao với cột <pm>_clean và <pm>_flag."""
    out = df.copy().sort_index()
    out = out[~out.index.duplicated(keep="last")]
    for col in pm_cols:
        s = out[col].astype(float)
        flag = pd.Series("ok", index=s.index, dtype=object)
        bad = (s < PM_RANGE[0]) | (s > PM_RANGE[1])
        flag[bad] = "out_of_range"
        if rh_col in out:
            hum = (out[rh_col] > RH_UNRELIABLE) & ~bad
            flag[hum] = "high_rh"
            bad = bad | hum
        s = s.mask(bad)
        q1 = s.rolling(iqr_window, min_periods=30).quantile(0.25)
        q3 = s.rolling(iqr_window, min_periods=30).quantile(0.75)
        iqr = q3 - q1
        beyond = (s < q1 - iqr_k * iqr) | (s > q3 + iqr_k * iqr)
        # Chỉ coi là ngoại lai khi vượt rào IQR VÀ nhảy đột ngột so với mẫu liền trước,
        # để không xoá nhầm các đỉnh ô nhiễm thật diễn ra liên tục.
        spike = (s - s.shift(1)).abs() > 3 * iqr.clip(lower=1.0)
        outl = (beyond & spike).fillna(False)
        flag[outl] = "outlier"
        s = s.mask(outl)
        out[f"{col}_clean"] = s.interpolate(method="time", limit=MAX_INTERP_GAP, limit_area="inside")
        out[f"{col}_flag"] = flag
    return out


def resample_hourly(df: pd.DataFrame, cols, min_frac: float = 0.75, samples_per_hour: int = 60) -> pd.DataFrame:
    """Trung bình 1 giờ, chỉ giữ giờ có >= min_frac số mẫu kỳ vọng."""
    g = df[list(cols)].resample("1h")
    mean, cnt = g.mean(), g.count()
    return mean.where(cnt >= min_frac * samples_per_hour)


class MinMaxScaler:
    """x' = (x - min)/(max - min). fit() CHỈ trên tập huấn luyện để tránh rò rỉ dữ liệu."""
    def fit(self, x):
        x = np.asarray(x, float)
        self.min_ = np.nanmin(x, axis=0)
        self.max_ = np.nanmax(x, axis=0)
        self.range_ = np.where(self.max_ - self.min_ == 0, 1.0, self.max_ - self.min_)
        return self
    def transform(self, x):
        return (np.asarray(x, float) - self.min_) / self.range_
    def inverse_transform(self, x):
        return np.asarray(x, float) * self.range_ + self.min_


def make_windows(arr: np.ndarray, look_back: int, horizon: int, target_col: int = 0):
    """X[t] = arr[t-look_back:t, :]; y[t] = arr[t+horizon-1, target_col] (dự báo trực tiếp h bước)."""
    X, y = [], []
    for t in range(look_back, len(arr) - horizon + 1):
        X.append(arr[t - look_back:t, :])
        y.append(arr[t + horizon - 1, target_col])
    return np.asarray(X), np.asarray(y)


def chronological_split(n: int, train=0.7, val=0.15):
    """Chia theo trình tự thời gian, không xáo trộn."""
    i, j = int(n * train), int(n * (train + val))
    return slice(0, i), slice(i, j), slice(j, n)
