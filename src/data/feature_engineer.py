"""
src/data/feature_engineer.py
────────────────────────────
Rich feature engineering for AQI time-series forecasting.

Design principles:
- All transforms operate within each (city, parameter) group to prevent leakage.
- Cyclical encodings replace raw periodic integers to avoid discontinuities.
- Lag / rolling features capture autocorrelation across multiple time scales.
- Weather features (if present) add exogenous drivers of pollution.
- AQI category is encoded as an ordinal so the model can exploit non-linear risk thresholds.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from src.utils.aqi import series_to_aqi
from src.utils.logger import get_logger

logger = get_logger()


# ── helpers ───────────────────────────────────────────────────────────────────


def _cyclical(series: pd.Series, period: float) -> tuple[pd.Series, pd.Series]:
    """Sine / cosine encoding of a periodic feature."""
    radians = 2 * np.pi * series / period
    return np.sin(radians), np.cos(radians)


def _group_transform(df: pd.DataFrame, fn, *args, **kwargs) -> pd.Series:
    """Apply fn per (city, parameter) group and restore original index order."""
    return (
        df.groupby(["city", "parameter"], group_keys=False)["value"]
        .transform(fn, *args, **kwargs)
    )


# ── main pipeline ─────────────────────────────────────────────────────────────


def engineer_features(df: pd.DataFrame, config: dict | None = None) -> pd.DataFrame:
    """
    Add 40+ features to a long-format AQI DataFrame.

    Expected input columns: datetime, city, city_id, parameter, value
    Optional weather columns: temperature, humidity, windspeed, precipitation, weathercode

    Returns the same DataFrame with additional feature columns (in-place copy).
    """
    cfg = (config or {}).get("features", {})
    lag_offsets: list[int] = cfg.get("lags", [1, 2, 3, 6, 12, 24, 48, 72, 168])
    roll_windows: list[int] = cfg.get("rolling_windows", [3, 6, 12, 24, 48, 168])
    ewma_spans: list[int] = cfg.get("ewma_spans", [6, 12, 24])

    df = df.sort_values(["city", "parameter", "datetime"]).copy()
    logger.info(f"Engineering features: {len(df):,} rows × ({df['city'].nunique()} cities, {df['parameter'].nunique()} pollutants)")

    dt = df["datetime"]

    # ── 1. Raw temporal ───────────────────────────────────────────────────────
    df["hour"]          = dt.dt.hour
    df["day_of_week"]   = dt.dt.dayofweek        # 0 = Monday
    df["day_of_month"]  = dt.dt.day
    df["month"]         = dt.dt.month
    df["quarter"]       = dt.dt.quarter
    df["day_of_year"]   = dt.dt.dayofyear
    df["week_of_year"]  = dt.dt.isocalendar().week.astype("int32")
    df["year"]          = dt.dt.year

    # ── 2. Binary temporal flags ──────────────────────────────────────────────
    df["is_weekend"]    = (df["day_of_week"] >= 5).astype("int8")
    # Rush hours: morning 7-9, evening 17-19
    df["is_rush_hour"]  = df["hour"].isin([7, 8, 9, 17, 18, 19]).astype("int8")
    # Night: 22-05
    df["is_night"]      = (df["hour"] >= 22) | (df["hour"] <= 5)
    df["is_night"]      = df["is_night"].astype("int8")
    # Business hours: weekday 9-18
    df["is_business_hour"] = ((df["day_of_week"] < 5) & (df["hour"].between(9, 18))).astype("int8")
    # Northern-hemisphere seasons (approximate)
    df["season"] = pd.cut(
        df["month"],
        bins=[0, 3, 6, 9, 12],
        labels=[0, 1, 2, 3],   # winter, spring, summer, autumn
        include_lowest=True,
    ).astype("float32")

    # ── 3. Cyclical encodings ─────────────────────────────────────────────────
    # Avoids the integer discontinuity at midnight / year boundary
    df["hour_sin"],   df["hour_cos"]   = _cyclical(df["hour"],         24)
    df["dow_sin"],    df["dow_cos"]    = _cyclical(df["day_of_week"],   7)
    df["month_sin"],  df["month_cos"]  = _cyclical(df["month"],        12)
    df["doy_sin"],    df["doy_cos"]    = _cyclical(df["day_of_year"], 365)

    # ── 4. Lag features ───────────────────────────────────────────────────────
    for lag in lag_offsets:
        df[f"lag_{lag}h"] = _group_transform(df, lambda x, l=lag: x.shift(l))

    # ── 5. Rolling statistics ─────────────────────────────────────────────────
    for window in roll_windows:
        g = df.groupby(["city", "parameter"], group_keys=False)["value"]
        kw = dict(min_periods=1)
        df[f"roll_mean_{window}h"] = g.transform(lambda x, w=window: x.rolling(w, **kw).mean())
        df[f"roll_std_{window}h"]  = g.transform(lambda x, w=window: x.rolling(w, **kw).std().fillna(0))
        df[f"roll_max_{window}h"]  = g.transform(lambda x, w=window: x.rolling(w, **kw).max())
        df[f"roll_min_{window}h"]  = g.transform(lambda x, w=window: x.rolling(w, **kw).min())

    # ── 6. Exponential weighted moving average ────────────────────────────────
    for span in ewma_spans:
        df[f"ewma_{span}h"] = _group_transform(
            df, lambda x, s=span: x.ewm(span=s, adjust=False).mean()
        )

    # ── 7. Rate-of-change / momentum ─────────────────────────────────────────
    df["delta_1h"]         = _group_transform(df, lambda x: x.diff(1))
    df["delta_3h"]         = _group_transform(df, lambda x: x.diff(3))
    df["delta_24h"]        = _group_transform(df, lambda x: x.diff(24))
    df["pct_change_24h"]   = (
        _group_transform(df, lambda x: x.pct_change(24))
        .clip(-1.0, 10.0)   # cap extreme ratios
    )
    # Acceleration: second difference
    df["accel_1h"]         = _group_transform(df, lambda x: x.diff(1).diff(1))

    # ── 8. Quantile normalised value (0-1 per group) ──────────────────────────
    # Helps the model understand relative severity within a city's history.
    def _minmax_scale(x: pd.Series) -> pd.Series:
        lo, hi = x.min(), x.max()
        return (x - lo) / (hi - lo + 1e-9)

    df["value_scaled"] = _group_transform(df, _minmax_scale)

    # ── 9. AQI conversion + category encoding ─────────────────────────────────
    # Compute per-parameter AQI as an additional feature
    aqi_frames = []
    for (city, param), grp in df.groupby(["city", "parameter"]):
        aqi_col = series_to_aqi(grp["value"], param)
        aqi_frames.append(aqi_col)
    df["aqi"] = pd.concat(aqi_frames).reindex(df.index)
    df["aqi"] = df["aqi"].fillna(-1).astype("float32")

    # Ordinal AQI category bucket (0=Good … 5=Hazardous)
    df["aqi_category"] = pd.cut(
        df["aqi"].clip(0, 500),
        bins=[0, 50, 100, 150, 200, 300, 500],
        labels=[0, 1, 2, 3, 4, 5],
        include_lowest=True,
    ).astype("float32")

    # ── 10. Weather interaction features (if weather columns present) ──────────
    if "temperature" in df.columns:
        df["temp_sq"] = df["temperature"] ** 2            # HVAC heating + cooling
        if "windspeed" in df.columns:
            df["temp_wind_product"] = df["temperature"] * df["windspeed"]  # dispersion proxy
        if "humidity" in df.columns:
            df["humidex"] = (                              # apparent temperature
                df["temperature"]
                + 0.5555 * (6.11 * np.exp(5417.7530 * (1/273.16 - 1/(273.16 + df["temperature"]))) * df["humidity"] / 100 - 10)
            ).clip(-50, 80)

    if "windspeed" in df.columns:
        # Low wind → pollutants accumulate; high wind → dispersion
        df["wind_calm"]  = (df["windspeed"] < 3).astype("int8")
        df["wind_speed_log"] = np.log1p(df["windspeed"])

    if "precipitation" in df.columns:
        df["is_raining"] = (df["precipitation"] > 0.1).astype("int8")
        # Rain washes out PM → interaction with value
        if "temperature" in df.columns:
            df["rain_x_pm"] = df["is_raining"] * df["value"]

    # ── 11. Parameter one-hot (aids multi-series models) ─────────────────────
    for param in ["pm25", "pm10", "o3", "no2"]:
        df[f"is_{param}"] = (df["parameter"] == param).astype("int8")

    # ── report ────────────────────────────────────────────────────────────────
    feature_cols = [c for c in df.columns if c not in {"datetime", "city", "city_id", "parameter", "value", "unit", "lat", "lon"}]
    logger.info(f"Feature engineering complete: {len(feature_cols)} feature columns added.")
    return df
