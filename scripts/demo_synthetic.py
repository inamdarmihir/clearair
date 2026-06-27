"""scripts/demo_synthetic.py — Run the full pipeline on synthetic data (no API needed)."""

import sys
from pathlib import Path

# Make sure project root is on the path
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

import numpy as np
import pandas as pd

from src.data.cleaner import add_features, clean_data
from src.models.evaluator import evaluate
from src.utils.config import load_config
from src.utils.logger import get_logger, setup_logger
from src.visualization.plotter import plot_dashboard, plot_forecast, plot_metrics


# ── Synthetic data generation ─────────────────────────────────────────────────


def make_synthetic(tickers: list[str], n_days: int = 730, seed: int = 42) -> pd.DataFrame:
    """Generate synthetic price series with trend + seasonality + noise."""
    rng = np.random.default_rng(seed)
    dates = pd.date_range(end=pd.Timestamp.today().normalize(), periods=n_days, freq="D")

    rows = []
    for ticker in tickers:
        trend = np.linspace(100, 200, n_days) + rng.normal(0, 1, n_days).cumsum()
        seasonal = 10 * np.sin(np.linspace(0, 4 * np.pi, n_days))
        noise = rng.normal(0, 3, n_days)
        prices = np.maximum(trend + seasonal + noise, 10)

        for date, price in zip(dates, prices):
            rows.append({"date": date, "ticker": ticker, "close": round(price, 4), "volume": int(rng.integers(1_000_000, 10_000_000))})

    return pd.DataFrame(rows)


# ── Minimal synthetic forecaster ─────────────────────────────────────────────


def synthetic_forecast(df: pd.DataFrame, horizon: int = 30) -> pd.DataFrame:
    """
    Lightweight linear-extrapolation forecast — stand-in for TimesFM when the
    model cannot be loaded (e.g. running the demo offline).
    """
    results = []
    for ticker, group in df.groupby("ticker"):
        group = group.sort_values("date").reset_index(drop=True)
        prices = group["close"].values
        n = len(prices)
        x = np.arange(n)

        # Fit a degree-2 polynomial to the last 90 days
        window = min(90, n)
        coeffs = np.polyfit(x[-window:], prices[-window:], deg=2)
        poly = np.poly1d(coeffs)

        future_x = np.arange(n, n + horizon)
        preds = poly(future_x)
        std = prices[-window:].std()

        last_date = pd.to_datetime(group["date"].iloc[-1])
        future_dates = pd.date_range(start=last_date + pd.Timedelta(days=1), periods=horizon, freq="D")

        for date, pred in zip(future_dates, preds):
            results.append({
                "ticker": ticker,
                "date": date,
                "predicted_close": max(pred, 0),
                "quantile_10": max(pred - 1.28 * std, 0),
                "quantile_90": max(pred + 1.28 * std, 0),
            })

    return pd.DataFrame(results)


# ── Main ──────────────────────────────────────────────────────────────────────


def main() -> None:
    config = load_config()
    setup_logger(config["logging"]["level"])
    logger = get_logger()

    logger.info("Running synthetic demo (no TimesFM model required).")

    tickers = config["data"]["yfinance"]["tickers"]
    horizon = config["model"]["horizon_length"]

    # Ensure output dirs exist
    for key in ("plots_dir", "predictions_dir", "reports_dir"):
        Path(config["output"][key]).mkdir(parents=True, exist_ok=True)

    # 1. Generate data
    logger.info("Generating synthetic data…")
    raw_df = make_synthetic(tickers, n_days=730)

    # 2. Clean
    logger.info("Cleaning data…")
    clean_df = clean_data(raw_df, config)
    clean_df = add_features(clean_df)

    # 3. Forecast
    logger.info(f"Running synthetic forecast (horizon={horizon})…")
    predictions = synthetic_forecast(clean_df, horizon=horizon)
    predictions.to_csv("outputs/predictions/predictions.csv", index=False)

    # 4. Evaluate
    logger.info("Evaluating against pseudo holdout…")
    holdout = clean_df.groupby("ticker", group_keys=False).tail(horizon).copy()
    metrics_df = evaluate(holdout, predictions)
    metrics_df.to_csv("outputs/reports/metrics.csv", index=False)

    # 5. Plot
    logger.info("Generating plots…")
    plot_dir = config["output"]["plots_dir"]
    for ticker in tickers:
        plot_forecast(clean_df, predictions, ticker, output_dir=plot_dir)

    plot_dashboard(clean_df, predictions, metrics_df, output_dir=plot_dir)
    plot_metrics(metrics_df, output_dir=plot_dir)

    logger.info("Demo complete! Outputs saved to outputs/")
    logger.info("  Plots        → outputs/plots/")
    logger.info("  Predictions  → outputs/predictions/predictions.csv")
    logger.info("  Metrics      → outputs/reports/metrics.csv")
    logger.info("  Dashboard    → outputs/plots/dashboard.html")


if __name__ == "__main__":
    main()
