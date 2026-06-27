"""
src/data/fetcher.py
───────────────────
Fetch AQI data from OpenAQ v3 (API key required) → Open-Meteo weather.
Falls back to realistic synthetic data when the API is unavailable.
"""

from __future__ import annotations

import asyncio
import json
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any

import httpx
import pandas as pd

from src.utils.logger import get_logger

logger = get_logger()

OPENAQ_V3_BASE = "https://api.openaq.org/v3"
OPEN_METEO_BASE = "https://api.open-meteo.com/v1"


# ── Location discovery ────────────────────────────────────────────────────────


async def _find_location_id(
    city: dict[str, Any],
    parameter: str,
    radius_km: int = 50,
    timeout: int = 30,
    api_key: str | None = None,
) -> int | None:
    if not api_key:
        return None   # v3 requires a key

    headers = {"X-API-Key": api_key}
    params = {
        "coordinates": f"{city['lat']},{city['lon']}",
        "radius": radius_km * 1000,
        "limit": 10,
    }
    async with httpx.AsyncClient(timeout=timeout, headers=headers) as client:
        try:
            r = await client.get(f"{OPENAQ_V3_BASE}/locations", params=params)
            r.raise_for_status()
            results = r.json().get("results", [])
            if results:
                return results[0]["id"]
        except Exception as exc:
            logger.debug(f"[{city['name']}] location lookup: {exc}")
    return None


async def _fetch_measurements(
    location_id: int,
    parameter: str,
    days: int = 60,
    api_key: str | None = None,
    timeout: int = 30,
) -> list[dict[str, Any]]:
    if not api_key:
        return []

    headers = {"X-API-Key": api_key}
    date_to   = datetime.now(timezone.utc)
    date_from = date_to - timedelta(days=days)
    all_results: list[dict] = []
    page = 1

    async with httpx.AsyncClient(timeout=timeout, headers=headers) as client:
        while len(all_results) < 50_000:
            params = {
                "location_id": location_id,
                "parameter": parameter,
                "date_from": date_from.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "date_to": date_to.strftime("%Y-%m-%dT%H:%M:%SZ"),
                "limit": 1000,
                "page": page,
                "sort": "asc",
            }
            try:
                r = await client.get(f"{OPENAQ_V3_BASE}/measurements", params=params)
                r.raise_for_status()
                data = r.json()
            except Exception as exc:
                logger.debug(f"measurements page {page}: {exc}")
                break

            batch = data.get("results", [])
            if not batch:
                break
            all_results.extend(batch)
            found = data.get("meta", {}).get("found", 0)
            if len(all_results) >= found:
                break
            page += 1
            await asyncio.sleep(0.2)

    return all_results


def _measurements_to_df(
    results: list[dict[str, Any]],
    city: dict[str, Any],
    parameter: str,
) -> pd.DataFrame:
    rows = []
    for m in results:
        val = m.get("value")
        if val is None or val < 0:
            continue
        rows.append({
            "datetime":  pd.to_datetime(m["date"]["utc"], utc=True),
            "city":      city["name"],
            "city_id":   city["id"],
            "parameter": parameter,
            "value":     float(val),
            "unit":      m.get("unit", "µg/m³"),
            "lat":       city["lat"],
            "lon":       city["lon"],
        })
    if not rows:
        return pd.DataFrame()

    df = pd.DataFrame(rows).sort_values("datetime")
    df = (
        df.set_index("datetime")
        .groupby(["city", "city_id", "parameter", "unit", "lat", "lon"])
        .resample("1h")["value"]
        .mean()
        .reset_index()
    )
    return df


# ── Weather features ──────────────────────────────────────────────────────────


async def fetch_weather(
    lat: float,
    lon: float,
    past_days: int = 60,
    timeout: int = 30,
) -> pd.DataFrame:
    """Hourly weather from Open-Meteo (free, no key needed)."""
    params = {
        "latitude": lat,
        "longitude": lon,
        "hourly": "temperature_2m,relativehumidity_2m,windspeed_10m,precipitation,weathercode",
        "past_days": min(past_days, 92),
        "forecast_days": 3,
        "timezone": "UTC",
    }
    async with httpx.AsyncClient(timeout=timeout) as client:
        try:
            r = await client.get(f"{OPEN_METEO_BASE}/forecast", params=params)
            r.raise_for_status()
            data = r.json()
        except Exception as exc:
            logger.warning(f"weather fetch failed ({lat},{lon}): {exc}")
            return pd.DataFrame()

    hourly = data.get("hourly", {})
    if not hourly:
        return pd.DataFrame()

    return pd.DataFrame({
        "datetime":     pd.to_datetime(hourly["time"], utc=True),
        "temperature":  hourly.get("temperature_2m"),
        "humidity":     hourly.get("relativehumidity_2m"),
        "windspeed":    hourly.get("windspeed_10m"),
        "precipitation": hourly.get("precipitation"),
        "weathercode":  hourly.get("weathercode"),
    })


# ── OpenAQ async (with synthetic fallback per city) ───────────────────────────

class _LocationCache:
    def __init__(self, cache_dir: str = "outputs/cache"):
        self._path = Path(cache_dir) / "location_ids.json"
        self._path.parent.mkdir(parents=True, exist_ok=True)
        self._data: dict[str, int] = {}
        if self._path.exists():
            self._data = json.loads(self._path.read_text())

    def get(self, key: str) -> int | None:
        return self._data.get(key)

    def set(self, key: str, val: int) -> None:
        self._data[key] = val
        self._path.write_text(json.dumps(self._data, indent=2))


_location_cache = _LocationCache()


async def _fetch_city_parameter(
    city: dict[str, Any],
    parameter: str,
    config: dict,
) -> pd.DataFrame:
    """Fetch one city × pollutant. Returns synthetic if API unavailable."""
    from src.data.synthetic_data import CITY_PROFILES, generate_synthetic_aqi

    openaq_cfg = config["data"].get("openaq", {})
    api_key    = openaq_cfg.get("api_key")
    radius     = openaq_cfg.get("search_radius_km", 50)
    timeout    = openaq_cfg.get("request_timeout_s", 30)
    days       = config["data"].get("history_days", 60)

    # Try real API if key provided
    if api_key:
        cache_key   = f"{city['id']}_{parameter}"
        location_id = _location_cache.get(cache_key)
        if location_id is None:
            location_id = await _find_location_id(city, parameter, radius, timeout, api_key)
            if location_id:
                _location_cache.set(cache_key, location_id)

        if location_id:
            results = await _fetch_measurements(location_id, parameter, days, api_key, timeout)
            if results:
                df = _measurements_to_df(results, city, parameter)
                if not df.empty:
                    logger.info(f"[{city['name']}] {parameter}: {len(df):,} real rows from OpenAQ")
                    # Merge weather
                    wx = await fetch_weather(city["lat"], city["lon"], days, timeout)
                    if not wx.empty:
                        df = df.merge(wx, on="datetime", how="left")
                    return df

    # Fall back to synthetic
    logger.info(f"[{city['name']}] {parameter}: using synthetic data (no API key / unreachable)")
    mini_cfg = {**config, "data": {**config["data"], "cities": [city], "pollutants": [parameter]}}
    return generate_synthetic_aqi(mini_cfg)


async def fetch_openaq_async(config: dict) -> pd.DataFrame:
    """Fetch all cities × pollutants concurrently."""
    cities    = config["data"]["cities"]
    pollutants = config["data"].get("pollutants", ["pm25"])

    tasks = [
        _fetch_city_parameter(city, param, config)
        for city in cities
        for param in pollutants
    ]
    results = await asyncio.gather(*tasks, return_exceptions=True)

    frames = []
    for r in results:
        if isinstance(r, Exception):
            logger.error(f"fetch task failed: {r}")
        elif isinstance(r, pd.DataFrame) and not r.empty:
            frames.append(r)

    if not frames:
        raise RuntimeError("No AQI data available.")

    combined = pd.concat(frames, ignore_index=True)
    logger.info(
        f"Total: {len(combined):,} rows | "
        f"{combined['city'].nunique()} cities | "
        f"{combined['parameter'].nunique()} pollutants"
    )
    return combined


# ── Dispatcher ────────────────────────────────────────────────────────────────


def fetch_data(config: dict) -> pd.DataFrame:
    """Synchronous entry-point for the batch pipeline."""
    source = config["data"].get("source", "openaq")

    if source == "openaq":
        return asyncio.run(fetch_openaq_async(config))

    if source == "csv":
        c   = config["data"]["csv"]
        df  = pd.read_csv(c["path"], parse_dates=[c["date_column"]])
        df  = df.rename(columns={
            c["date_column"]:      "datetime",
            c["value_column"]:     "value",
            c["city_column"]:      "city",
            c["parameter_column"]: "parameter",
        })
        df["datetime"] = pd.to_datetime(df["datetime"], utc=True)
        return df

    raise ValueError(f"Unsupported source: '{source}'")
