"""main.py — ClearAir: AQI forecast pipeline and API server entry point."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

from src.data.cleaner import clean_data
from src.data.feature_engineer import engineer_features
from src.data.fetcher import fetch_data
from src.models.evaluator import evaluate
from src.models.timesfm_wrapper import TimesFMForecaster
from src.utils.aqi import concentration_to_aqi, get_category_label
from src.utils.config import load_config
from src.utils.logger import get_logger, setup_logger


# ── CLI ───────────────────────────────────────────────────────────────────────


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="ClearAir — Urban Air Quality Index Forecasting Platform",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  python main.py                    # run batch forecast pipeline
  python main.py --serve            # start FastAPI server (for Next.js UI)
  python main.py --cities delhi     # single-city batch run
  python main.py --pollutant o3     # forecast ozone only
        """,
    )
    parser.add_argument("--config", default="config/config.yaml", help="YAML config path")
    parser.add_argument("--serve", action="store_true", help="Start FastAPI server instead of batch run")
    parser.add_argument("--cities", nargs="+", help="Override city IDs to process")
    parser.add_argument("--pollutant", choices=["pm25", "pm10", "o3", "no2"], help="Override pollutant")
    parser.add_argument("--no-eval", action="store_true", help="Skip hold-out evaluation")
    parser.add_argument("--no-features", action="store_true", help="Skip feature engineering (faster)")
    return parser.parse_args()


# ── Batch pipeline ────────────────────────────────────────────────────────────


def run_batch(config: dict, forecaster: TimesFMForecaster, logger, args) -> None:
    """Fetch → clean → (feature eng) → forecast → evaluate → save."""

    # Optionally filter cities / pollutants from CLI
    if args.cities:
        all_cities = {c["id"]: c for c in config["data"]["cities"]}
        config["data"]["cities"] = [all_cities[cid] for cid in args.cities if cid in all_cities]
        if not config["data"]["cities"]:
            logger.error(f"None of {args.cities} match configured cities.")
            sys.exit(1)

    if args.pollutant:
        config["data"]["pollutants"] = [args.pollutant]

    # ── Fetch ──────────────────────────────────────────────────────────
    logger.info("── Step 1/5: Fetching data ────────────────────────────")
    raw_df = fetch_data(config)
    logger.info(f"Raw data: {len(raw_df):,} rows")

    # ── Clean ──────────────────────────────────────────────────────────
    logger.info("── Step 2/5: Cleaning ─────────────────────────────────")
    clean_df = clean_data(raw_df, config)

    # ── Feature engineering ────────────────────────────────────────────
    if not args.no_features:
        logger.info("── Step 3/5: Feature engineering ──────────────────────")
        enriched_df = engineer_features(clean_df, config)
    else:
        enriched_df = clean_df

    # ── Forecast ───────────────────────────────────────────────────────
    logger.info("── Step 4/5: Forecasting ──────────────────────────────")
    predictions = forecaster.predict(enriched_df)

    if predictions.empty:
        logger.warning("No predictions generated. Exiting.")
        return

    # Attach AQI to predictions
    predictions["aqi"] = predictions.apply(
        lambda row: concentration_to_aqi(row["predicted_value"], row["parameter"]), axis=1
    )
    predictions["category"] = predictions["aqi"].map(
        lambda a: get_category_label(a) if a is not None else "Unknown"
    )

    # ── Evaluate ───────────────────────────────────────────────────────
    if not args.no_eval:
        logger.info("── Step 5/5: Evaluating ───────────────────────────────")
        # Pseudo holdout: last `horizon` rows of actual data
        horizon = config["model"]["horizon_length"]
        holdout = (
            enriched_df.groupby(["city", "parameter"], group_keys=False)
            .apply(lambda g: g.sort_values("datetime").tail(horizon))
            .reset_index(drop=True)
        )
        metrics = evaluate(holdout, predictions)
        _save(metrics, config["output"]["reports_dir"], "metrics.csv")

    # ── Save ───────────────────────────────────────────────────────────
    _save(predictions, config["output"]["predictions_dir"], "predictions.csv")
    logger.info("── Pipeline complete ────────────────────────────────────")


def _save(df: pd.DataFrame, out_dir: str, filename: str) -> None:
    path = Path(out_dir)
    path.mkdir(parents=True, exist_ok=True)
    df.to_csv(path / filename, index=False)
    logger.info(f"Saved {len(df):,} rows → {path / filename}")


# ── Entry point ───────────────────────────────────────────────────────────────


def main() -> None:
    args = parse_args()
    config = load_config(args.config)
    setup_logger(config)
    logger = get_logger()

    if args.serve:
        logger.info("Starting ClearAir API server …")
        from src.api.server import serve
        serve(args.config)
        return

    forecaster = TimesFMForecaster(config)
    forecaster.load()
    run_batch(config, forecaster, logger, args)


if __name__ == "__main__":
    main()
