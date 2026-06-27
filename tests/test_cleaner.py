"""tests/test_cleaner.py — Unit tests for AQI data cleaning pipeline."""

from __future__ import annotations

from datetime import datetime, timezone

import numpy as np
import pandas as pd
import pytest

from src.data.cleaner import clean_data, fill_missing, remove_outliers


# ── Fixtures ──────────────────────────────────────────────────────────────────


def _make_aqi_df(
    n: int = 500,
    city: str = "TestCity",
    parameter: str = "pm25",
    with_outliers: bool = False,
    with_gaps: bool = False,
    start: str = "2024-01-01",
) -> pd.DataFrame:
    """Minimal AQI DataFrame for testing."""
    dates = pd.date_range(start, periods=n, freq="1h", tz="UTC")
    values = np.abs(np.random.normal(loc=25, scale=5, size=n)).astype("float32")

    if with_outliers:
        outlier_idx = np.random.choice(n, size=int(n * 0.05), replace=False)
        values[outlier_idx] = 1500.0  # well above physical cap

    df = pd.DataFrame(
        {
            "datetime": dates,
            "city": city,
            "city_id": city.lower().replace(" ", "-"),
            "parameter": parameter,
            "value": values,
            "unit": "µg/m³",
            "lat": 40.7128,
            "lon": -74.006,
        }
    )

    if with_gaps:
        drop_idx = np.random.choice(n, size=int(n * 0.1), replace=False)
        df.loc[drop_idx, "value"] = np.nan

    return df


@pytest.fixture
def minimal_config() -> dict:
    return {
        "cleaning": {
            "outlier_iqr_multiplier": 2.5,
            "value_caps": {"pm25": 500.0, "pm10": 600.0, "o3": 400.0, "no2": 400.0},
            "min_data_points": 200,
            "fill_method": "linear",
            "max_interpolation_gap_h": 6,
        }
    }


# ── remove_outliers ───────────────────────────────────────────────────────────


def test_remove_outliers_replaces_extremes() -> None:
    s = pd.Series([10, 12, 11, 13, 500, 9, 11, 10])
    cleaned = remove_outliers(s, multiplier=2.5)
    assert cleaned.isna().any(), "Extreme value should become NaN."
    assert cleaned.notna().sum() > 0


def test_remove_outliers_preserves_normal_values() -> None:
    s = pd.Series(np.abs(np.random.normal(20, 3, 200)))
    cleaned = remove_outliers(s, multiplier=2.5)
    # Most values should survive
    assert cleaned.notna().mean() > 0.90


def test_remove_outliers_non_negative() -> None:
    s = pd.Series([10, 20, -5, 15, 8])
    # Negative values should be treated as outliers (IQR will flag them)
    cleaned = remove_outliers(s, multiplier=1.5)
    remaining = cleaned.dropna()
    assert (remaining >= 0).all()


# ── fill_missing ──────────────────────────────────────────────────────────────


def test_fill_missing_linear() -> None:
    s = pd.Series([1.0, np.nan, np.nan, 4.0, 5.0])
    filled = fill_missing(s, method="linear", max_gap=6)
    assert filled.notna().all()
    # Linear interp between 1.0 and 4.0 over 3 steps
    assert abs(filled.iloc[1] - 2.0) < 0.1
    assert abs(filled.iloc[2] - 3.0) < 0.1


def test_fill_missing_forward() -> None:
    s = pd.Series([1.0, np.nan, np.nan, np.nan, 5.0])
    filled = fill_missing(s, method="forward", max_gap=6)
    assert filled.iloc[1] == pytest.approx(1.0)
    assert filled.iloc[3] == pytest.approx(1.0)


def test_fill_missing_respects_max_gap() -> None:
    """Gaps longer than max_gap should remain NaN."""
    s = pd.Series([1.0] + [np.nan] * 10 + [2.0])
    filled = fill_missing(s, method="linear", max_gap=3)
    # Internal NaNs beyond gap=3 should still be NaN
    assert filled.iloc[5].item() != filled.iloc[5].item()  # NaN check via float identity


# ── clean_data ────────────────────────────────────────────────────────────────


def test_clean_data_removes_hard_cap(minimal_config) -> None:
    df = _make_aqi_df(n=500, with_outliers=True)
    result = clean_data(df, minimal_config)
    cap = minimal_config["cleaning"]["value_caps"]["pm25"]
    assert (result["value"] <= cap).all(), "Hard cap not applied."


def test_clean_data_returns_hourly_grid(minimal_config) -> None:
    df = _make_aqi_df(n=500)
    result = clean_data(df, minimal_config)
    city_df = result[result["city"] == "TestCity"].sort_values("datetime")
    diffs = city_df["datetime"].diff().dropna()
    # All diffs should be 1 hour (to the second)
    assert (diffs == pd.Timedelta("1h")).all()


def test_clean_data_drops_short_series(minimal_config) -> None:
    df = _make_aqi_df(n=50)  # below min_data_points=200
    with pytest.raises(RuntimeError):
        clean_data(df, minimal_config)


def test_clean_data_multi_city(minimal_config) -> None:
    cities = ["Alpha", "Beta"]
    frames = [_make_aqi_df(n=500, city=c) for c in cities]
    df = pd.concat(frames, ignore_index=True)
    result = clean_data(df, minimal_config)
    assert set(result["city"].unique()) == set(cities)


def test_clean_data_fills_gaps(minimal_config) -> None:
    df = _make_aqi_df(n=500, with_gaps=True)
    result = clean_data(df, minimal_config)
    # After cleaning, null fraction should be very low (only long gaps remain)
    assert result["value"].isna().mean() < 0.05
