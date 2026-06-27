"""src/models/evaluator.py — Forecast accuracy metrics for AQI predictions."""

from __future__ import annotations

import numpy as np
import pandas as pd

from src.utils.logger import get_logger

logger = get_logger()


# ── Metric functions ───────────────────────────────────────────────────────────


def _mae(actual: np.ndarray, predicted: np.ndarray) -> float:
    return float(np.mean(np.abs(actual - predicted)))


def _rmse(actual: np.ndarray, predicted: np.ndarray) -> float:
    return float(np.sqrt(np.mean((actual - predicted) ** 2)))


def _mape(actual: np.ndarray, predicted: np.ndarray) -> float:
    """Mean Absolute Percentage Error (excludes zero actuals)."""
    mask = actual != 0
    if not mask.any():
        return float("nan")
    return float(np.mean(np.abs((actual[mask] - predicted[mask]) / actual[mask])) * 100)


def _smape(actual: np.ndarray, predicted: np.ndarray) -> float:
    """Symmetric MAPE — defined on all actuals including zero."""
    denom = (np.abs(actual) + np.abs(predicted)) / 2
    mask = denom > 0
    if not mask.any():
        return float("nan")
    return float(np.mean(np.abs(actual[mask] - predicted[mask]) / denom[mask]) * 100)


def _skill_score(actual: np.ndarray, predicted: np.ndarray) -> float:
    """
    Naïve skill score: fraction of improvement over a 24h persistence baseline.
    Positive → model beats persistence. Negative → worse than persistence.
    """
    if len(actual) < 25:
        return float("nan")
    naive_rmse = _rmse(actual[24:], actual[:-24])
    model_rmse = _rmse(actual[24:], predicted[24:])
    if naive_rmse == 0:
        return float("nan")
    return float(1.0 - model_rmse / naive_rmse)


METRIC_FNS = {
    "MAE":         _mae,
    "RMSE":        _rmse,
    "MAPE":        _mape,
    "sMAPE":       _smape,
    "SkillScore":  _skill_score,
}


# ── Evaluator ─────────────────────────────────────────────────────────────────


def evaluate(actual_df: pd.DataFrame, predicted_df: pd.DataFrame) -> pd.DataFrame:
    """
    Compare actual vs predicted values for each (city, parameter) series.

    Joins on [datetime, city, parameter] and returns per-series metrics.

    Args:
        actual_df:    Long-format DataFrame with [datetime, city, parameter, value].
        predicted_df: Long-format DataFrame with [datetime, city, parameter, predicted_value].

    Returns:
        DataFrame with columns [city, parameter, MAE, RMSE, MAPE, sMAPE, SkillScore].
    """
    merged = predicted_df.merge(
        actual_df[["datetime", "city", "parameter", "value"]],
        on=["datetime", "city", "parameter"],
        how="inner",
    )

    if merged.empty:
        logger.warning("No overlapping timestamps found between actuals and predictions.")
        return pd.DataFrame(columns=["city", "parameter", *METRIC_FNS.keys()])

    rows = []
    for (city, param), grp in merged.groupby(["city", "parameter"]):
        actual    = grp["value"].values.astype(float)
        predicted = grp["predicted_value"].values.astype(float)
        row = {"city": city, "parameter": param}
        for name, fn in METRIC_FNS.items():
            row[name] = fn(actual, predicted)
        rows.append(row)

    results = pd.DataFrame(rows)
    logger.info(f"Evaluation complete for {len(results)} series.")
    logger.info(results.to_string(index=False))
    return results
