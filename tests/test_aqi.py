"""tests/test_aqi.py — Unit tests for AQI calculation utilities."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from src.utils.aqi import (
    compute_overall_aqi,
    concentration_to_aqi,
    get_category_label,
    series_to_aqi,
)


# ── concentration_to_aqi ──────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "concentration, parameter, expected_range",
    [
        (6.0,   "pm25", (0, 50)),     # Good
        (20.0,  "pm25", (51, 100)),   # Moderate
        (45.0,  "pm25", (101, 150)),  # Unhealthy for Sensitive
        (100.0, "pm25", (151, 200)),  # Unhealthy
        (200.0, "pm25", (201, 300)),  # Very Unhealthy
        (300.0, "pm25", (301, 500)),  # Hazardous
        (30.0,  "pm10", (0, 50)),     # Good
        (-1.0,  "pm25", None),        # invalid → None
        (0.03,  "o3",   (0, 50)),     # Good ozone
    ],
)
def test_concentration_to_aqi_range(concentration, parameter, expected_range) -> None:
    result = concentration_to_aqi(concentration, parameter)
    if expected_range is None:
        assert result is None
    else:
        lo, hi = expected_range
        assert result is not None
        assert lo <= result <= hi, f"Expected AQI in [{lo}, {hi}] for {parameter}={concentration}, got {result}"


def test_concentration_to_aqi_unknown_parameter() -> None:
    assert concentration_to_aqi(10.0, "unknown_gas") is None


def test_concentration_to_aqi_nan() -> None:
    assert concentration_to_aqi(float("nan"), "pm25") is None


# ── get_category_label ────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    "aqi, expected_label",
    [
        (25,  "Good"),
        (75,  "Moderate"),
        (125, "Unhealthy for Sensitive Groups"),
        (175, "Unhealthy"),
        (250, "Very Unhealthy"),
        (400, "Hazardous"),
    ],
)
def test_get_category_label(aqi, expected_label) -> None:
    assert get_category_label(aqi) == expected_label


# ── series_to_aqi ─────────────────────────────────────────────────────────────


def test_series_to_aqi_vectorised() -> None:
    s = pd.Series([6.0, 20.0, 45.0, 100.0, np.nan])
    result = series_to_aqi(s, "pm25")
    assert result.iloc[0] is not None and result.iloc[0] <= 50
    assert result.iloc[1] is not None and 51 <= result.iloc[1] <= 100
    assert pd.isna(result.iloc[-1]) or result.iloc[-1] is None


# ── compute_overall_aqi ───────────────────────────────────────────────────────


def test_compute_overall_aqi_max() -> None:
    aqis = {"pm25": 42, "pm10": 30, "o3": 80, "no2": 15}
    overall, dominant = compute_overall_aqi(aqis)
    assert overall == 80
    assert dominant == "o3"


def test_compute_overall_aqi_handles_none() -> None:
    aqis = {"pm25": None, "pm10": 45}
    overall, dominant = compute_overall_aqi(aqis)
    assert overall == 45
    assert dominant == "pm10"


def test_compute_overall_aqi_all_none() -> None:
    overall, dominant = compute_overall_aqi({"pm25": None, "pm10": None})
    assert overall == 0
