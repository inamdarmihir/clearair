"""src/data/streaming_pipeline.py — Polling loop: fetch fresh AQI → forecast → callback."""

from __future__ import annotations

import asyncio
import time
from datetime import datetime, timezone

import pandas as pd

from src.data.cleaner import clean_data
from src.data.feature_engineer import engineer_features
from src.data.fetcher import fetch_openaq_async
from src.models.timesfm_wrapper import TimesFMForecaster
from src.utils.logger import get_logger

logger = get_logger()


class StreamingPipeline:
    """
    Continuously fetches fresh AQI data from OpenAQ and re-runs the
    forecast on each cycle.

    Usage::

        pipeline = StreamingPipeline(config, forecaster)
        pipeline.run(cycles=5, on_prediction=lambda df: print(df.head()))
    """

    def __init__(self, config: dict, forecaster: TimesFMForecaster):
        self.config = config
        self.forecaster = forecaster
        self._history: pd.DataFrame = pd.DataFrame()

    # ── Public API ─────────────────────────────────────────────────────────────

    def load_history(self, df: pd.DataFrame) -> None:
        """Seed the history buffer with pre-fetched, cleaned data."""
        self._history = df.copy()
        logger.info(f"History buffer seeded with {len(df):,} rows.")

    def run(self, cycles: int = 0, on_prediction=None) -> None:
        """
        Poll OpenAQ, re-forecast, and call on_prediction(predictions_df) each cycle.

        Args:
            cycles: Number of cycles to run. 0 = run forever.
            on_prediction: Optional callable(predictions_df) invoked after each forecast.
        """
        interval_s: int = self.config["data"].get("openaq", {}).get("streaming_interval_s", 3600)
        cycle = 0

        while cycles == 0 or cycle < cycles:
            cycle += 1
            logger.info(f"── Streaming cycle {cycle} / {'∞' if cycles == 0 else cycles} ──")

            # Fetch fresh data
            try:
                fresh = asyncio.run(fetch_openaq_async(self.config))
                fresh_clean = clean_data(fresh, self.config)
                fresh_enriched = engineer_features(fresh_clean, self.config)
            except Exception as exc:
                logger.error(f"Fetch/clean failed in cycle {cycle}: {exc}")
                time.sleep(interval_s)
                continue

            # Merge into rolling history buffer
            self._merge_fresh(fresh_enriched)

            # Forecast
            try:
                predictions = self.forecaster.predict(self._history)
            except Exception as exc:
                logger.error(f"Forecast failed in cycle {cycle}: {exc}")
                time.sleep(interval_s)
                continue

            if on_prediction is not None:
                try:
                    on_prediction(predictions)
                except Exception as exc:
                    logger.error(f"on_prediction callback error: {exc}")

            if cycles and cycle >= cycles:
                break

            logger.info(f"Sleeping {interval_s}s until next cycle …")
            time.sleep(interval_s)

    # ── Internal ───────────────────────────────────────────────────────────────

    def _merge_fresh(self, fresh: pd.DataFrame) -> None:
        """Append new rows, deduplicate, and keep a rolling window."""
        if self._history.empty:
            self._history = fresh.copy()
            return

        combined = pd.concat([self._history, fresh], ignore_index=True)
        combined = combined.drop_duplicates(subset=["datetime", "city", "parameter"])

        # Keep at most context_length * 2 rows per (city, parameter) group
        max_rows = self.config["model"].get("context_length", 512) * 2
        self._history = (
            combined
            .groupby(["city", "parameter"], group_keys=False)
            .apply(lambda g: g.sort_values("datetime").tail(max_rows))
            .reset_index(drop=True)
        )
        logger.debug(f"History buffer: {len(self._history):,} rows after merge.")
