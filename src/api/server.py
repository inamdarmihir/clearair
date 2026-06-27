"""
src/api/server.py
─────────────────
FastAPI REST server for the ClearAir AQI Forecasting Platform.

Endpoints:
  GET /health                            — liveness check
  GET /api/cities                        — list available cities
  GET /api/current/{city_id}             — current AQI + health advisory
  GET /api/forecast/{city_id}            — 72h forecast (TimesFM)
  GET /api/compare                       — multi-city AQI snapshot

Run:
  uvicorn src.api.server:app --reload --host 0.0.0.0 --port 8000
"""

from __future__ import annotations

import asyncio
import time
from collections.abc import AsyncGenerator
from contextlib import asynccontextmanager
from datetime import datetime, timezone
from functools import lru_cache
from typing import Any

import numpy as np
import pandas as pd
import uvicorn
from fastapi import FastAPI, HTTPException, Query
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel

from src.data.cleaner import clean_data
from src.data.feature_engineer import engineer_features
from src.data.fetcher import fetch_openaq_async, fetch_weather
from src.models.evaluator import evaluate
from src.models.timesfm_wrapper import TimesFMForecaster
from src.utils.aqi import (
    CATEGORIES,
    concentration_to_aqi,
    compute_overall_aqi,
    get_category_label,
    get_health_info,
)
from src.utils.config import load_config
from src.utils.logger import get_logger

logger = get_logger()

# ── Config + shared state ─────────────────────────────────────────────────────

CONFIG: dict[str, Any] = {}
FORECASTER: TimesFMForecaster | None = None

# In-memory cache: key → (timestamp, payload)
_CACHE: dict[str, tuple[float, Any]] = {}


def _cache_ttl_seconds() -> int:
    return CONFIG.get("api", {}).get("forecast_cache_ttl_min", 30) * 60


def _cache_get(key: str) -> Any | None:
    entry = _CACHE.get(key)
    if entry is None:
        return None
    ts, payload = entry
    if time.time() - ts > _cache_ttl_seconds():
        del _CACHE[key]
        return None
    return payload


def _cache_set(key: str, payload: Any) -> None:
    _CACHE[key] = (time.time(), payload)


# ── App lifecycle ─────────────────────────────────────────────────────────────


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator:
    global CONFIG, FORECASTER
    logger.info("ClearAir API starting up …")
    CONFIG = load_config()
    FORECASTER = TimesFMForecaster(CONFIG)
    FORECASTER.load()
    logger.info("ClearAir API ready.")
    yield
    logger.info("ClearAir API shutting down.")


app = FastAPI(
    title="ClearAir AQI Forecast API",
    description="Urban Air Quality Index forecasting powered by TimesFM",
    version="1.0.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],   # tighten in production
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ── Pydantic response models ──────────────────────────────────────────────────


class PollutantReading(BaseModel):
    value: float | None
    unit: str
    aqi: int | None


class HealthInfo(BaseModel):
    risk_level: str
    sensitive_groups: bool
    recommendations: list[str]


class CurrentAQIResponse(BaseModel):
    city: str
    city_id: str
    timestamp: str
    pollutants: dict[str, PollutantReading]
    overall_aqi: int
    category: str
    dominant_pollutant: str
    health: HealthInfo


class ForecastPoint(BaseModel):
    datetime: str
    value: float
    lower: float
    upper: float


class HistoryPoint(BaseModel):
    datetime: str
    value: float


class ForecastMetrics(BaseModel):
    mae: float
    rmse: float
    smape: float


class ForecastResponse(BaseModel):
    city: str
    city_id: str
    pollutant: str
    unit: str
    generated_at: str
    history: list[HistoryPoint]
    forecast: list[ForecastPoint]
    current_aqi: int | None
    current_category: str | None
    metrics: ForecastMetrics | None


class CityCompareItem(BaseModel):
    city_id: str
    city: str
    current_aqi: int
    category: str
    trend_24h: float | None
    forecast_peak: int | None
    forecast_peak_at: str | None


class CompareResponse(BaseModel):
    pollutant: str
    cities: list[CityCompareItem]


# ── Data fetching helpers ─────────────────────────────────────────────────────


async def _get_city_data(city: dict, pollutant: str) -> pd.DataFrame | None:
    """Fetch, clean, and engineer features for a single city × pollutant."""
    cache_key = f"data_{city['id']}_{pollutant}"
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached

    # Minimal single-city config to reuse fetch pipeline
    mini_cfg = {
        **CONFIG,
        "data": {
            **CONFIG["data"],
            "cities": [city],
            "pollutants": [pollutant],
        },
    }
    try:
        raw = await fetch_openaq_async(mini_cfg)
        if raw.empty:
            return None
        cleaned = clean_data(raw, CONFIG)
        enriched = engineer_features(cleaned, CONFIG)
        _cache_set(cache_key, enriched)
        return enriched
    except Exception as exc:
        logger.error(f"Data pipeline failed for {city['id']}/{pollutant}: {exc}")
        return None


def _city_by_id(city_id: str) -> dict | None:
    for c in CONFIG.get("data", {}).get("cities", []):
        if c["id"] == city_id:
            return c
    return None


# ── Endpoints ─────────────────────────────────────────────────────────────────


@app.get("/health")
async def health() -> dict:
    return {
        "status": "ok",
        "model_loaded": FORECASTER is not None and FORECASTER.is_loaded,
        "cache_entries": len(_CACHE),
        "timestamp": datetime.now(timezone.utc).isoformat(),
    }


@app.get("/api/cities")
async def list_cities() -> dict:
    return {"cities": CONFIG.get("data", {}).get("cities", [])}


@app.get("/api/current/{city_id}", response_model=CurrentAQIResponse)
async def get_current(city_id: str) -> CurrentAQIResponse:
    city = _city_by_id(city_id)
    if city is None:
        raise HTTPException(status_code=404, detail=f"City '{city_id}' not found.")

    pollutants = CONFIG["data"].get("pollutants", ["pm25"])
    readings: dict[str, PollutantReading] = {}
    pollutant_aqis: dict[str, int | None] = {}
    timestamp = datetime.now(timezone.utc).isoformat()

    for param in pollutants:
        df = await _get_city_data(city, param)
        if df is None or df.empty:
            readings[param] = PollutantReading(value=None, unit="µg/m³", aqi=None)
            pollutant_aqis[param] = None
            continue

        last_row = df.sort_values("datetime").iloc[-1]
        val = float(last_row["value"])
        aqi_val = concentration_to_aqi(val, param)
        unit = str(last_row.get("unit", "µg/m³"))
        readings[param] = PollutantReading(value=round(val, 2), unit=unit, aqi=aqi_val)
        pollutant_aqis[param] = aqi_val
        timestamp = last_row["datetime"].isoformat()

    overall_aqi, dominant = compute_overall_aqi(pollutant_aqis)
    category_label = get_category_label(overall_aqi)
    health_info = get_health_info(category_label)

    return CurrentAQIResponse(
        city=city["name"],
        city_id=city_id,
        timestamp=timestamp,
        pollutants=readings,
        overall_aqi=overall_aqi,
        category=category_label,
        dominant_pollutant=dominant,
        health=HealthInfo(**health_info),
    )


@app.get("/api/forecast/{city_id}", response_model=ForecastResponse)
async def get_forecast(
    city_id: str,
    pollutant: str = Query("pm25", description="Pollutant code: pm25 | pm10 | o3 | no2"),
    hours: int = Query(72, ge=1, le=168, description="Forecast horizon in hours"),
) -> ForecastResponse:
    city = _city_by_id(city_id)
    if city is None:
        raise HTTPException(status_code=404, detail=f"City '{city_id}' not found.")

    cache_key = f"forecast_{city_id}_{pollutant}_{hours}"
    cached = _cache_get(cache_key)
    if cached is not None:
        return cached

    df = await _get_city_data(city, pollutant)
    if df is None or df.empty:
        raise HTTPException(
            status_code=503,
            detail=f"No data available for {city['name']} / {pollutant}. Try again later.",
        )

    if not FORECASTER or not FORECASTER.is_loaded:
        raise HTTPException(status_code=503, detail="Forecasting model not loaded yet.")

    # Override horizon if requested
    original_horizon = FORECASTER.horizon_length
    FORECASTER.horizon_length = hours

    try:
        predictions = FORECASTER.predict(df)
    finally:
        FORECASTER.horizon_length = original_horizon

    if predictions.empty:
        raise HTTPException(status_code=500, detail="Forecast returned no data.")

    pred_rows = predictions[predictions["city"] == city["name"]]
    unit = str(df["unit"].iloc[0]) if "unit" in df.columns else "µg/m³"

    # History: last 7 days
    history_df = (
        df[df["city"] == city["name"]]
        .sort_values("datetime")
        .tail(7 * 24)
        [["datetime", "value"]]
        .dropna()
    )

    history = [
        HistoryPoint(
            datetime=row["datetime"].isoformat(),
            value=round(float(row["value"]), 2),
        )
        for _, row in history_df.iterrows()
    ]

    forecast = [
        ForecastPoint(
            datetime=row["datetime"].isoformat(),
            value=round(float(row["predicted_value"]), 2),
            lower=round(float(row["lower_bound"]), 2),
            upper=round(float(row["upper_bound"]), 2),
        )
        for _, row in pred_rows.iterrows()
    ]

    # Current AQI from latest actual
    last_val = float(history_df["value"].iloc[-1]) if not history_df.empty else None
    current_aqi = concentration_to_aqi(last_val, pollutant) if last_val is not None else None
    current_category = get_category_label(current_aqi) if current_aqi is not None else None

    # Metrics (evaluate against holdout if we have enough overlap)
    metrics_out: ForecastMetrics | None = None
    try:
        # Use second-to-last week as pseudo holdout
        holdout_df = df[df["city"] == city["name"]].sort_values("datetime")
        if len(holdout_df) >= hours * 2:
            actual_cut  = holdout_df.iloc[-(hours * 2):-hours]
            pred_pseudo = holdout_df.iloc[-hours:]
            if len(actual_cut) == len(pred_pseudo):
                act = actual_cut["value"].values.astype(float)
                prd = pred_pseudo["value"].values.astype(float)
                from src.models.evaluator import _mae, _rmse, _smape
                metrics_out = ForecastMetrics(
                    mae=round(_mae(act, prd), 2),
                    rmse=round(_rmse(act, prd), 2),
                    smape=round(_smape(act, prd), 2),
                )
    except Exception:
        pass

    response = ForecastResponse(
        city=city["name"],
        city_id=city_id,
        pollutant=pollutant,
        unit=unit,
        generated_at=datetime.now(timezone.utc).isoformat(),
        history=history,
        forecast=forecast,
        current_aqi=current_aqi,
        current_category=current_category,
        metrics=metrics_out,
    )
    _cache_set(cache_key, response)
    return response


@app.get("/api/compare", response_model=CompareResponse)
async def compare_cities(
    cities: str = Query(..., description="Comma-separated city IDs"),
    pollutant: str = Query("pm25", description="Pollutant code"),
) -> CompareResponse:
    city_ids = [c.strip() for c in cities.split(",")]
    items: list[CityCompareItem] = []

    async def _city_snapshot(city_id: str) -> CityCompareItem | None:
        city = _city_by_id(city_id)
        if city is None:
            return None
        df = await _get_city_data(city, pollutant)
        if df is None or df.empty:
            return None

        sorted_df = df[df["city"] == city["name"]].sort_values("datetime")
        last_val = float(sorted_df["value"].iloc[-1]) if not sorted_df.empty else 0.0
        current_aqi = concentration_to_aqi(last_val, pollutant) or 0
        category = get_category_label(current_aqi)

        # 24h trend: current vs 24h ago
        if len(sorted_df) >= 24:
            val_24h_ago = float(sorted_df["value"].iloc[-24])
            trend_24h: float | None = round(last_val - val_24h_ago, 2)
        else:
            trend_24h = None

        # Quick naive forecast peak
        if FORECASTER and FORECASTER.is_loaded:
            try:
                preds = FORECASTER.predict(df)
                city_preds = preds[preds["city"] == city["name"]]
                if not city_preds.empty:
                    peak_idx = city_preds["predicted_value"].idxmax()
                    peak_row = city_preds.loc[peak_idx]
                    forecast_peak = concentration_to_aqi(float(peak_row["predicted_value"]), pollutant)
                    forecast_peak_at = peak_row["datetime"].isoformat()
                else:
                    forecast_peak = None
                    forecast_peak_at = None
            except Exception:
                forecast_peak = None
                forecast_peak_at = None
        else:
            forecast_peak = None
            forecast_peak_at = None

        return CityCompareItem(
            city_id=city_id,
            city=city["name"],
            current_aqi=current_aqi,
            category=category,
            trend_24h=trend_24h,
            forecast_peak=forecast_peak,
            forecast_peak_at=forecast_peak_at,
        )

    tasks = [_city_snapshot(cid) for cid in city_ids]
    results = await asyncio.gather(*tasks)
    items = [r for r in results if r is not None]

    return CompareResponse(pollutant=pollutant, cities=items)


# ── Entry point ───────────────────────────────────────────────────────────────


def serve(config_path: str = "config/config.yaml") -> None:
    """Start the API server (called from main.py --serve)."""
    cfg = load_config(config_path)
    api_cfg = cfg.get("api", {})
    uvicorn.run(
        "src.api.server:app",
        host=api_cfg.get("host", "0.0.0.0"),
        port=api_cfg.get("port", 8000),
        reload=False,
        log_level="info",
    )


if __name__ == "__main__":
    serve()
