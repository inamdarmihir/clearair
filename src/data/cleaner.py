"""src/data/cleaner.py — Clean and preprocess raw AQI DataFrames."""

from __future__ import annotations

import numpy as np
import pandas as pd

from src.utils.logger import get_logger

logger = get_logger()

# ── Physical plausibility caps (µg/m³ except where noted) ────────────────────

DEFAULT_CAPS: dict[str, float] = {
    "pm25": 500.0,
    "pm10": 600.0,
    "o3":   400.0,
    "no2":  400.0,
    "co":  50_000.0,
    "so2":  200.0,
}


# ── Outlier detection ─────────────────────────────────────────────────────────


def _iqr_bounds(series: pd.Series, multiplier: float) -> tuple[float, float]:
    q1, q3 = series.quantile(0.25), series.quantile(0.75)
    iqr = q3 - q1
    return max(0.0, q1 - multiplier * iqr), q3 + multiplier * iqr


def remove_outliers(series: pd.Series, multiplier: float = 2.5) -> pd.Series:
    """Replace IQR-based outliers with NaN. Values < 0 are always NaN."""
    lo, hi = _iqr_bounds(series, multiplier)
    return series.where((series >= lo) & (series <= hi))


# ── Gap filling ───────────────────────────────────────────────────────────────


def fill_missing(series: pd.Series, method: str = "linear", max_gap: int = 6) -> pd.Series:
    """
    Fill NaN values.
    - method='linear': linear interpolation, honouring max_gap.
    - method='forward': forward fill.
    - method='backward': backward fill.
    """
    if method == "linear":
        return series.interpolate(method="linear", limit=max_gap, limit_direction="both")
    if method == "forward":
        return series.ffill(limit=max_gap)
    if method == "backward":
        return series.bfill(limit=max_gap)
    return series


# ── Per-series cleaning ───────────────────────────────────────────────────────


def _clean_series(group: pd.DataFrame, cfg: dict) -> pd.DataFrame | None:
    """
    Clean a single (city, parameter) group.
    Returns None if the series is too short after cleaning.
    """
    min_pts = cfg["cleaning"].get("min_data_points", 200)
    iqr_mult = cfg["cleaning"].get("outlier_iqr_multiplier", 2.5)
    fill_method = cfg["cleaning"].get("fill_method", "linear")
    max_gap = cfg["cleaning"].get("max_interpolation_gap_h", 6)
    parameter = group["parameter"].iloc[0]
    value_cap = cfg["cleaning"].get("value_caps", DEFAULT_CAPS).get(parameter, 9999.0)

    result = group.copy().sort_values("datetime").reset_index(drop=True)

    # Hard physical cap first
    result["value"] = result["value"].clip(0.0, value_cap)

    # Ensure regular hourly grid — reindex and fill
    idx = pd.date_range(
        result["datetime"].min(),
        result["datetime"].max(),
        freq="1h",
        tz="UTC",
    )
    result = result.set_index("datetime").reindex(idx)
    result.index.name = "datetime"
    result = result.infer_objects()

    # Forward-fill string/metadata columns
    for col in ["city", "city_id", "parameter", "unit", "lat", "lon"]:
        if col in result.columns:
            result[col] = result[col].ffill().bfill()

    # Outlier removal (on raw values before fill)
    result["value"] = remove_outliers(result["value"], multiplier=iqr_mult)

    # Interpolate gaps
    result["value"] = fill_missing(result["value"], method=fill_method, max_gap=max_gap)

    result = result.reset_index()

    # Require minimum length
    non_null = result["value"].notna().sum()
    if non_null < min_pts:
        city_name = result["city"].dropna().iloc[0] if result["city"].notna().any() else "?"
        logger.warning(
            f"[{city_name}] {parameter}: only {non_null} valid points after cleaning "
            f"(need {min_pts}) — dropping series."
        )
        return None

    return result


# ── Public API ────────────────────────────────────────────────────────────────


def clean_data(df: pd.DataFrame, config: dict) -> pd.DataFrame:
    """
    Clean the full multi-city, multi-pollutant AQI DataFrame.

    Steps per (city, parameter) group:
    1. Hard physical cap
    2. Resample to regular hourly grid
    3. IQR outlier removal
    4. Gap interpolation
    5. Drop series too short for modelling

    Returns a unified DataFrame with consistently-typed columns.
    """
    groups = []
    for (city, param), grp in df.groupby(["city", "parameter"], sort=False):
        cleaned = _clean_series(grp, config)
        if cleaned is not None:
            groups.append(cleaned)

    if not groups:
        raise RuntimeError("All series were dropped during cleaning — check min_data_points and data quality.")

    result = pd.concat(groups, ignore_index=True)
    result["datetime"] = pd.to_datetime(result["datetime"], utc=True)
    result["value"]    = result["value"].astype("float32")
    result             = result.sort_values(["city", "parameter", "datetime"])

    logger.info(
        f"Cleaning complete: {len(result):,} rows | "
        f"{result['city'].nunique()} cities | "
        f"{result['parameter'].nunique()} pollutants"
    )
    return result
