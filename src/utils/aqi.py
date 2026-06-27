"""src/utils/aqi.py — US EPA AQI calculations, categories, and health recommendations."""

from __future__ import annotations

import numpy as np
import pandas as pd

# ── US EPA AQI breakpoints ────────────────────────────────────────────────────
# Source: https://www.airnow.gov/aqi/aqi-basics/
# Each entry: (C_low, C_high, I_low, I_high)

_PM25_BREAKPOINTS = [
    (0.0,    12.0,   0,   50),
    (12.1,   35.4,  51,  100),
    (35.5,   55.4, 101,  150),
    (55.5,  150.4, 151,  200),
    (150.5, 250.4, 201,  300),
    (250.5, 350.4, 301,  400),
    (350.5, 500.4, 401,  500),
]

_PM10_BREAKPOINTS = [
    (0,    54,    0,   50),
    (55,   154,  51,  100),
    (155,  254, 101,  150),
    (255,  354, 151,  200),
    (355,  424, 201,  300),
    (425,  504, 301,  400),
    (505,  604, 401,  500),
]

_O3_BREAKPOINTS_8H = [
    (0.000, 0.054,   0,   50),
    (0.055, 0.070,  51,  100),
    (0.071, 0.085, 101,  150),
    (0.086, 0.105, 151,  200),
    (0.106, 0.200, 201,  300),
]

_NO2_BREAKPOINTS = [
    (0,    53,    0,   50),
    (54,   100,  51,  100),
    (101,  360, 101,  150),
    (361,  649, 151,  200),
    (650, 1249, 201,  300),
    (1250, 1649, 301, 400),
    (1650, 2049, 401, 500),
]

_BREAKPOINTS: dict[str, list] = {
    "pm25": _PM25_BREAKPOINTS,
    "pm10": _PM10_BREAKPOINTS,
    "o3": _O3_BREAKPOINTS_8H,
    "no2": _NO2_BREAKPOINTS,
}

# ── AQI categories ─────────────────────────────────────────────────────────────

CATEGORIES = [
    {"label": "Good",                             "range": (0, 50),   "color": "#22c55e", "emoji": "🟢"},
    {"label": "Moderate",                         "range": (51, 100), "color": "#eab308", "emoji": "🟡"},
    {"label": "Unhealthy for Sensitive Groups",   "range": (101, 150),"color": "#f97316", "emoji": "🟠"},
    {"label": "Unhealthy",                        "range": (151, 200),"color": "#ef4444", "emoji": "🔴"},
    {"label": "Very Unhealthy",                   "range": (201, 300),"color": "#a855f7", "emoji": "🟣"},
    {"label": "Hazardous",                        "range": (301, 500),"color": "#7f1d1d", "emoji": "⚫"},
]

HEALTH_RECOMMENDATIONS: dict[str, dict] = {
    "Good": {
        "risk_level": "low",
        "sensitive_groups": False,
        "recommendations": [
            "Air quality is satisfactory — enjoy outdoor activities.",
            "Great day for a run, cycle, or any outdoor exercise.",
        ],
    },
    "Moderate": {
        "risk_level": "moderate",
        "sensitive_groups": True,
        "recommendations": [
            "Unusually sensitive people should consider reducing prolonged or heavy exertion.",
            "Watch for symptoms such as coughing or shortness of breath.",
            "Most people can continue outdoor activities normally.",
        ],
    },
    "Unhealthy for Sensitive Groups": {
        "risk_level": "high",
        "sensitive_groups": True,
        "recommendations": [
            "People with heart or lung disease, the elderly, and children should reduce prolonged or heavy exertion.",
            "Everyone else can still be outside but should take more frequent breaks.",
            "Keep windows closed if indoor AQI is lower.",
        ],
    },
    "Unhealthy": {
        "risk_level": "high",
        "sensitive_groups": True,
        "recommendations": [
            "Everyone should reduce prolonged or heavy outdoor exertion.",
            "People with heart or lung disease, the elderly, and children should avoid all physical outdoor activity.",
            "Consider wearing an N95 mask outdoors.",
            "Keep windows and doors closed.",
        ],
    },
    "Very Unhealthy": {
        "risk_level": "very_high",
        "sensitive_groups": True,
        "recommendations": [
            "Everyone should avoid prolonged outdoor exertion.",
            "Sensitive groups should remain indoors with windows closed.",
            "Use air purifiers if available.",
            "N95 mask strongly recommended for any outdoor exposure.",
        ],
    },
    "Hazardous": {
        "risk_level": "extreme",
        "sensitive_groups": True,
        "recommendations": [
            "Health emergency — everyone should avoid all outdoor activity.",
            "Stay indoors with windows and doors sealed.",
            "Use air purifiers on maximum setting.",
            "Seek medical attention if you experience breathing difficulty.",
        ],
    },
}


# ── Core AQI formula ──────────────────────────────────────────────────────────


def _concentration_to_aqi(concentration: float, breakpoints: list) -> float | None:
    """
    Apply the linear interpolation formula:
        AQI = ((I_high - I_low) / (C_high - C_low)) * (C - C_low) + I_low
    Returns None if concentration is outside all breakpoint ranges.
    """
    for c_low, c_high, i_low, i_high in breakpoints:
        if c_low <= concentration <= c_high:
            return ((i_high - i_low) / (c_high - c_low)) * (concentration - c_low) + i_low
    return None


def concentration_to_aqi(concentration: float, parameter: str) -> int | None:
    """
    Convert a raw concentration reading to US EPA AQI.

    Args:
        concentration: raw measurement value (µg/m³ for PM, ppm for O₃/CO)
        parameter: 'pm25' | 'pm10' | 'o3' | 'no2'

    Returns:
        Integer AQI value (0–500) or None if out of range.
    """
    if concentration < 0 or np.isnan(concentration):
        return None
    bp = _BREAKPOINTS.get(parameter)
    if bp is None:
        return None
    result = _concentration_to_aqi(concentration, bp)
    if result is None:
        return None
    return int(round(result))


def get_category(aqi: int) -> dict:
    """Return the full category dict for a given AQI value."""
    for cat in CATEGORIES:
        lo, hi = cat["range"]
        if lo <= aqi <= hi:
            return cat
    # Clamp to Hazardous if above 500
    return CATEGORIES[-1]


def get_category_label(aqi: int) -> str:
    return get_category(aqi)["label"]


def get_category_color(aqi: int) -> str:
    return get_category(aqi)["color"]


def get_health_info(category_label: str) -> dict:
    return HEALTH_RECOMMENDATIONS.get(category_label, HEALTH_RECOMMENDATIONS["Moderate"])


def compute_overall_aqi(pollutant_aqis: dict[str, int | None]) -> tuple[int, str]:
    """
    Overall AQI = max of individual pollutant AQIs.
    Returns (overall_aqi, dominant_pollutant).
    """
    valid = {k: v for k, v in pollutant_aqis.items() if v is not None}
    if not valid:
        return 0, "pm25"
    dominant = max(valid, key=lambda k: valid[k])
    return valid[dominant], dominant


# ── Vectorised helpers for DataFrames ─────────────────────────────────────────


def series_to_aqi(series: pd.Series, parameter: str) -> pd.Series:
    """Apply concentration_to_aqi element-wise to a Series."""
    return series.map(lambda v: concentration_to_aqi(v, parameter) if pd.notna(v) else None)
