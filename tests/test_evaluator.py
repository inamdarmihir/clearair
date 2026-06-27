"""tests/test_evaluator.py — Unit tests for AQI forecast evaluation metrics."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from src.models.evaluator import (
    METRIC_FNS,
    _mae,
    _mape,
    _rmse,
    _smape,
    evaluate,
)


# ── Individual metric functions ───────────────────────────────────────────────


def test_mae_perfect_forecast() -> None:
    a = np.array([10.0, 20.0, 30.0])
    assert _mae(a, a) == pytest.approx(0.0)


def test_mae_known_value() -> None:
    a = np.array([10.0, 20.0, 30.0])
    p = np.array([12.0, 18.0, 33.0])
    # |2| + |2| + |3| / 3 = 7/3
    assert _mae(a, p) == pytest.approx(7 / 3, rel=1e-4)


def test_rmse_perfect_forecast() -> None:
    a = np.array([5.0, 10.0, 15.0])
    assert _rmse(a, a) == pytest.approx(0.0)


def test_rmse_penalises_large_errors() -> None:
    a = np.array([10.0, 10.0])
    p1 = np.array([11.0, 11.0])   # constant 1 error
    p2 = np.array([10.0, 12.0])   # one large error
    # RMSE of p2 should be sqrt(2) ≈ 1.414
    assert _rmse(a, p2) == pytest.approx(np.sqrt(2), rel=1e-4)
    assert _rmse(a, p2) > _rmse(a, p1)


def test_mape_excludes_zero_actuals() -> None:
    a = np.array([0.0, 10.0, 20.0])
    p = np.array([1.0, 11.0, 22.0])
    # Only non-zero actuals: 10→11 (+10%), 20→22 (+10%) → MAPE=10%
    assert _mape(a, p) == pytest.approx(10.0, rel=1e-4)


def test_smape_symmetric_property() -> None:
    a = np.array([10.0])
    p1 = np.array([12.0])
    p2 = np.array([8.0])
    # sMAPE should be the same for symmetric over- and under-prediction
    assert abs(_smape(a, p1) - _smape(p1, a)) < 1e-6


def test_smape_perfect() -> None:
    a = np.array([15.0, 25.0, 35.0])
    assert _smape(a, a) == pytest.approx(0.0)


def test_all_metrics_return_float() -> None:
    rng = np.random.default_rng(42)
    a = rng.uniform(0, 100, 50)
    p = rng.uniform(0, 100, 50)
    for name, fn in METRIC_FNS.items():
        result = fn(a, p)
        assert isinstance(result, float), f"{name} should return float."


# ── evaluate() integration ────────────────────────────────────────────────────


def _make_eval_dfs(
    n_hours: int = 72,
    cities: list[str] | None = None,
    parameters: list[str] | None = None,
    noise_scale: float = 2.0,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Build matching actual + predicted DataFrames for evaluate()."""
    cities     = cities or ["CityA"]
    parameters = parameters or ["pm25"]
    dates      = pd.date_range("2024-01-01", periods=n_hours, freq="1h", tz="UTC")
    rng        = np.random.default_rng(0)

    actual_rows, pred_rows = [], []
    for city in cities:
        for param in parameters:
            values = rng.uniform(5, 80, n_hours)
            for i, dt in enumerate(dates):
                actual_rows.append({"datetime": dt, "city": city, "parameter": param, "value": values[i]})
                pred_rows.append({"datetime": dt, "city": city, "parameter": param, "predicted_value": values[i] + rng.normal(0, noise_scale)})

    return pd.DataFrame(actual_rows), pd.DataFrame(pred_rows)


def test_evaluate_returns_expected_columns() -> None:
    actual_df, predicted_df = _make_eval_dfs()
    results = evaluate(actual_df, predicted_df)
    for col in ["city", "parameter", "MAE", "RMSE", "MAPE", "sMAPE"]:
        assert col in results.columns


def test_evaluate_one_row_per_series() -> None:
    actual_df, predicted_df = _make_eval_dfs(cities=["A", "B"], parameters=["pm25", "pm10"])
    results = evaluate(actual_df, predicted_df)
    assert len(results) == 4  # 2 cities × 2 pollutants


def test_evaluate_metrics_are_non_negative() -> None:
    actual_df, predicted_df = _make_eval_dfs()
    results = evaluate(actual_df, predicted_df)
    for col in ["MAE", "RMSE", "MAPE", "sMAPE"]:
        assert (results[col] >= 0).all()


def test_evaluate_perfect_forecast_gives_zero_error() -> None:
    actual_df, predicted_df = _make_eval_dfs(noise_scale=0.0)
    results = evaluate(actual_df, predicted_df)
    assert results["MAE"].iloc[0] == pytest.approx(0.0, abs=1e-5)
    assert results["RMSE"].iloc[0] == pytest.approx(0.0, abs=1e-5)


def test_evaluate_no_overlap_returns_empty() -> None:
    actual_df, _ = _make_eval_dfs()
    # Shift predicted dates by 1 year → no overlap
    _, predicted_df = _make_eval_dfs()
    predicted_df["datetime"] = predicted_df["datetime"] + pd.DateOffset(years=1)
    results = evaluate(actual_df, predicted_df)
    assert results.empty


def test_evaluate_skill_score_present() -> None:
    actual_df, predicted_df = _make_eval_dfs(n_hours=200)
    results = evaluate(actual_df, predicted_df)
    assert "SkillScore" in results.columns
