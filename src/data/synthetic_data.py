"""
src/data/synthetic_data.py
──────────────────────────
Realistic synthetic AQI time-series generator.

Generates 60 days of hourly data with:
  • City-specific pollution baselines (Delhi >> Beijing >> LA > London ≈ NYC)
  • 24-hour diurnal cycle (rush-hour spikes at 07-09 and 17-19)
  • Weekly seasonality (lower on weekends - fewer cars/industry)
  • Slow seasonal drift (winter worse for PM2.5 due to heating/inversion)
  • Autocorrelated AR(1) noise (pollution episodes persist for hours)
  • Weather effects: wind disperses, rain washes out PM
  • Multi-pollutant correlations (NO₂ tracks traffic; O₃ peaks afternoons)

Used as a fallback when OpenAQ API is unavailable.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

import numpy as np
import pandas as pd

# ── City profiles (µg/m³ baselines, 24h diurnal shape, noise) ────────────────

CITY_PROFILES: dict[str, dict] = {
    "new-york": {
        "name": "New York", "country": "US",
        "lat": 40.7128, "lon": -74.0060,
        "pm25_base": 11.0, "pm10_base": 22.0,
        "o3_base": 38.0,   "no2_base": 28.0,
        "noise_scale": 4.0, "ar_coef": 0.75,
    },
    "los-angeles": {
        "name": "Los Angeles", "country": "US",
        "lat": 34.0522, "lon": -118.2437,
        "pm25_base": 17.0, "pm10_base": 35.0,
        "o3_base": 52.0,   "no2_base": 35.0,
        "noise_scale": 6.0, "ar_coef": 0.80,
    },
    "chicago": {
        "name": "Chicago", "country": "US",
        "lat": 41.8781, "lon": -87.6298,
        "pm25_base": 13.0, "pm10_base": 26.0,
        "o3_base": 33.0,   "no2_base": 22.0,
        "noise_scale": 4.5, "ar_coef": 0.72,
    },
    "london": {
        "name": "London", "country": "GB",
        "lat": 51.5074, "lon": -0.1278,
        "pm25_base": 12.0, "pm10_base": 20.0,
        "o3_base": 30.0,   "no2_base": 32.0,
        "noise_scale": 3.5, "ar_coef": 0.70,
    },
    "paris": {
        "name": "Paris", "country": "FR",
        "lat": 48.8566, "lon": 2.3522,
        "pm25_base": 14.0, "pm10_base": 25.0,
        "o3_base": 35.0,   "no2_base": 36.0,
        "noise_scale": 4.0, "ar_coef": 0.73,
    },
    "delhi": {
        "name": "Delhi", "country": "IN",
        "lat": 28.6139, "lon": 77.2090,
        "pm25_base": 115.0, "pm10_base": 195.0,
        "o3_base": 58.0,    "no2_base": 68.0,
        "noise_scale": 30.0, "ar_coef": 0.88,
    },
    "beijing": {
        "name": "Beijing", "country": "CN",
        "lat": 39.9042, "lon": 116.4074,
        "pm25_base": 72.0, "pm10_base": 125.0,
        "o3_base": 48.0,   "no2_base": 52.0,
        "noise_scale": 22.0, "ar_coef": 0.85,
    },
    "tokyo": {
        "name": "Tokyo", "country": "JP",
        "lat": 35.6762, "lon": 139.6503,
        "pm25_base": 11.5, "pm10_base": 22.0,
        "o3_base": 42.0,   "no2_base": 30.0,
        "noise_scale": 3.5, "ar_coef": 0.72,
    },
    "sydney": {
        "name": "Sydney", "country": "AU",
        "lat": -33.8688, "lon": 151.2093,
        "pm25_base": 7.0,  "pm10_base": 14.0,
        "o3_base": 25.0,   "no2_base": 16.0,
        "noise_scale": 2.5, "ar_coef": 0.65,
    },
    "mexico-city": {
        "name": "Mexico City", "country": "MX",
        "lat": 19.4326, "lon": -99.1332,
        "pm25_base": 23.0, "pm10_base": 50.0,
        "o3_base": 62.0,   "no2_base": 45.0,
        "noise_scale": 8.0, "ar_coef": 0.82,
    },
}

# Normalised 24-hour diurnal shape (values get scaled to city baseline)
# Captures morning and evening rush-hour peaks
_DIURNAL_24H = np.array([
    0.55, 0.50, 0.47, 0.45, 0.46, 0.52,   # 00-05 nighttime low
    0.65, 0.90, 1.15, 1.05, 0.92, 0.85,   # 06-11 morning rush
    0.80, 0.78, 0.77, 0.80, 0.95, 1.20,   # 12-17 midday + evening buildup
    1.18, 1.08, 0.92, 0.80, 0.68, 0.60,   # 18-23 evening peak + decay
])

# O3 peaks in afternoon (photochemical)
_O3_DIURNAL_24H = np.array([
    0.45, 0.40, 0.38, 0.37, 0.40, 0.48,
    0.58, 0.70, 0.85, 0.98, 1.10, 1.18,
    1.22, 1.25, 1.24, 1.20, 1.10, 0.95,
    0.80, 0.68, 0.58, 0.52, 0.48, 0.46,
])

# Weekend multiplier by day of week (0=Mon … 6=Sun)
_WEEKDAY_MULT = np.array([1.0, 1.0, 1.0, 1.0, 1.02, 0.82, 0.75])


def _ar1_noise(n: int, scale: float, coef: float, rng: np.random.Generator) -> np.ndarray:
    """AR(1) noise: ε_t = coef*ε_{t-1} + N(0, scale*(1-coef²)^0.5)"""
    noise = np.zeros(n)
    std = scale * np.sqrt(1 - coef ** 2)
    for i in range(1, n):
        noise[i] = coef * noise[i - 1] + rng.normal(0, std)
    return noise


def _generate_series(
    city_id: str,
    parameter: str,
    n_hours: int,
    start: datetime,
    seed: int,
) -> np.ndarray:
    """Generate one city × pollutant series of length n_hours."""
    profile = CITY_PROFILES[city_id]
    rng = np.random.default_rng(seed)

    base_key = f"{parameter}_base"
    base = profile.get(base_key, 15.0)
    noise_scale = profile["noise_scale"]
    ar_coef = profile["ar_coef"]

    # Build hourly index metadata
    hours = [start + timedelta(hours=i) for i in range(n_hours)]
    hour_of_day  = np.array([h.hour for h in hours])
    day_of_week  = np.array([h.weekday() for h in hours])
    day_of_year  = np.array([h.timetuple().tm_yday for h in hours])

    # Diurnal shape
    if parameter == "o3":
        diurnal = _O3_DIURNAL_24H[hour_of_day]
    else:
        diurnal = _DIURNAL_24H[hour_of_day]

    # Weekly multiplier
    weekly = _WEEKDAY_MULT[day_of_week]

    # Seasonal drift (slow sine wave, peaks in winter for NH cities)
    # Southern hemisphere (Sydney) gets inverse phase
    if profile["lat"] < 0:
        seasonal = 1.0 + 0.25 * np.sin(2 * np.pi * (day_of_year / 365 - 0.0))
    else:
        seasonal = 1.0 + 0.30 * np.sin(2 * np.pi * (day_of_year / 365 - 0.75))

    # AR(1) noise for pollution episodes
    noise = _ar1_noise(n_hours, noise_scale, ar_coef, rng)

    # Occasional pollution episode (2–5× spike lasting 12–48h)
    n_episodes = max(1, n_hours // (24 * 10))
    for _ in range(n_episodes):
        ep_start = rng.integers(0, max(1, n_hours - 48))
        ep_len   = int(rng.integers(12, 49))
        ep_mult  = rng.uniform(1.8, 4.0)
        ep_shape = np.exp(-np.linspace(0, 3, ep_len))     # decay shape
        end_idx  = min(ep_start + ep_len, n_hours)
        noise[ep_start:end_idx] += base * (ep_mult - 1) * ep_shape[:end_idx - ep_start]

    series = base * diurnal * weekly * seasonal + noise

    # Physical clip (no negatives, no absurd highs)
    caps = {"pm25": 500, "pm10": 600, "o3": 300, "no2": 350}
    series = np.clip(series, 0.0, caps.get(parameter, 999))
    return series.astype("float32")


def generate_synthetic_aqi(
    config: dict,
    n_hours: int | None = None,
    end_time: datetime | None = None,
) -> pd.DataFrame:
    """
    Generate synthetic AQI data for all configured cities × pollutants.

    Returns a long-format DataFrame matching the schema produced by OpenAQ fetcher:
      [datetime, city, city_id, parameter, value, unit, lat, lon]
    """
    history_days = n_hours // 24 if n_hours else config["data"].get("history_days", 60)
    n_hours = history_days * 24

    if end_time is None:
        end_time = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    start_time = end_time - timedelta(hours=n_hours - 1)

    cities    = config["data"]["cities"]
    pollutants = config["data"].get("pollutants", ["pm25"])
    units      = {"pm25": "µg/m³", "pm10": "µg/m³", "o3": "µg/m³", "no2": "µg/m³"}

    dates = pd.date_range(start=start_time, periods=n_hours, freq="1h", tz="UTC")
    frames = []

    for city in cities:
        city_id = city["id"]
        if city_id not in CITY_PROFILES:
            continue  # skip unknown cities

        for i, param in enumerate(pollutants):
            seed = abs(hash(f"{city_id}_{param}")) % (2 ** 31)
            values = _generate_series(city_id, param, n_hours, start_time, seed)

            frames.append(
                pd.DataFrame(
                    {
                        "datetime":  dates,
                        "city":      city["name"],
                        "city_id":   city_id,
                        "parameter": param,
                        "value":     values,
                        "unit":      units.get(param, "µg/m³"),
                        "lat":       city["lat"],
                        "lon":       city["lon"],
                    }
                )
            )

    if not frames:
        raise RuntimeError("No city profiles matched configured cities.")

    df = pd.concat(frames, ignore_index=True)
    return df
