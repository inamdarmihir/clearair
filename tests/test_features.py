"""tests/test_features.py — Unit tests for AQI feature engineering."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from src.data.feature_engineer import engineer_features


# ── Fixture ───────────────────────────────────────────────────────────────────


@pytest.fixture
def sample_df() -> pd.DataFrame:
    n = 400
    dates = pd.date_range("2024-01-01", periods=n, freq="1h", tz="UTC")
    rng = np.random.default_rng(42)
    return pd.DataFrame(
        {
            "datetime":  dates,
            "city":      "TestCity",
            "city_id":   "test-city",
            "parameter": "pm25",
            "value":     rng.uniform(5, 80, n).astype("float32"),
            "unit":      "µg/m³",
            "lat":       40.7,
            "lon":       -74.0,
        }
    )


@pytest.fixture
def minimal_config() -> dict:
    return {
        "features": {
            "lags": [1, 6, 24],
            "rolling_windows": [3, 24],
            "ewma_spans": [6],
        }
    }


# ── Structure ─────────────────────────────────────────────────────────────────


def test_engineer_features_no_rows_dropped(sample_df, minimal_config) -> None:
    """Feature engineering should never drop rows."""
    result = engineer_features(sample_df.copy(), minimal_config)
    assert len(result) == len(sample_df)


def test_engineer_features_original_columns_preserved(sample_df, minimal_config) -> None:
    """Original columns must all be present in output."""
    original_cols = set(sample_df.columns)
    result = engineer_features(sample_df.copy(), minimal_config)
    assert original_cols.issubset(set(result.columns))


def test_engineer_features_adds_many_columns(sample_df, minimal_config) -> None:
    result = engineer_features(sample_df.copy(), minimal_config)
    new_cols = set(result.columns) - set(sample_df.columns)
    assert len(new_cols) >= 20, f"Expected ≥20 new features, got {len(new_cols)}: {sorted(new_cols)}"


# ── Temporal features ─────────────────────────────────────────────────────────


def test_hour_range(sample_df, minimal_config) -> None:
    result = engineer_features(sample_df.copy(), minimal_config)
    assert result["hour"].between(0, 23).all()


def test_day_of_week_range(sample_df, minimal_config) -> None:
    result = engineer_features(sample_df.copy(), minimal_config)
    assert result["day_of_week"].between(0, 6).all()


def test_cyclical_encoding_bounds(sample_df, minimal_config) -> None:
    result = engineer_features(sample_df.copy(), minimal_config)
    for col in ["hour_sin", "hour_cos", "dow_sin", "dow_cos", "month_sin", "month_cos"]:
        assert result[col].between(-1.0, 1.0).all(), f"{col} out of [-1, 1]"


def test_is_weekend_correct(sample_df, minimal_config) -> None:
    result = engineer_features(sample_df.copy(), minimal_config)
    # Weekends should be 0 or 1 only
    assert set(result["is_weekend"].unique()).issubset({0, 1})


# ── Lag features ──────────────────────────────────────────────────────────────


def test_lag_columns_created(sample_df, minimal_config) -> None:
    result = engineer_features(sample_df.copy(), minimal_config)
    for lag in minimal_config["features"]["lags"]:
        assert f"lag_{lag}h" in result.columns, f"Missing lag_{lag}h"


def test_lag_1h_matches_shift(sample_df, minimal_config) -> None:
    result = engineer_features(sample_df.copy(), minimal_config)
    # lag_1h[i] == value[i-1] for rows where shift is defined
    expected = sample_df["value"].shift(1).values[10:]
    actual   = result["lag_1h"].values[10:]
    np.testing.assert_allclose(actual, expected, rtol=1e-4, equal_nan=True)


# ── Rolling features ──────────────────────────────────────────────────────────


def test_rolling_mean_columns_created(sample_df, minimal_config) -> None:
    result = engineer_features(sample_df.copy(), minimal_config)
    for w in minimal_config["features"]["rolling_windows"]:
        assert f"roll_mean_{w}h" in result.columns


def test_rolling_mean_non_negative(sample_df, minimal_config) -> None:
    result = engineer_features(sample_df.copy(), minimal_config)
    for w in minimal_config["features"]["rolling_windows"]:
        assert (result[f"roll_mean_{w}h"] >= 0).all()


# ── Weather interaction ───────────────────────────────────────────────────────


def test_weather_features_added_when_columns_present(sample_df, minimal_config) -> None:
    df = sample_df.copy()
    rng = np.random.default_rng(1)
    df["temperature"]   = rng.uniform(0, 35, len(df))
    df["windspeed"]     = rng.uniform(0, 20, len(df))
    df["precipitation"] = rng.uniform(0, 5, len(df)).round(1)

    result = engineer_features(df, minimal_config)
    assert "temp_sq"         in result.columns
    assert "wind_calm"       in result.columns
    assert "is_raining"      in result.columns


def test_weather_features_not_added_without_columns(sample_df, minimal_config) -> None:
    result = engineer_features(sample_df.copy(), minimal_config)
    assert "temp_sq"    not in result.columns
    assert "wind_calm"  not in result.columns


# ── AQI encoding ──────────────────────────────────────────────────────────────


def test_aqi_column_present(sample_df, minimal_config) -> None:
    result = engineer_features(sample_df.copy(), minimal_config)
    assert "aqi" in result.columns


def test_aqi_category_range(sample_df, minimal_config) -> None:
    result = engineer_features(sample_df.copy(), minimal_config)
    valid = result["aqi_category"].dropna()
    assert valid.between(0, 5).all()
