"""src/visualization/plotter.py — Plotting utilities for AQI time-series forecasting."""

from __future__ import annotations

from pathlib import Path

import matplotlib.dates as mdates
import matplotlib.patches as mpatches
import matplotlib.pyplot as plt
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots

from src.utils.aqi import CATEGORIES, get_category_color, get_category_label, concentration_to_aqi
from src.utils.logger import get_logger

logger = get_logger()

# ── Style ─────────────────────────────────────────────────────────────────────

plt.rcParams.update(
    {
        "figure.facecolor": "#0b1120",
        "axes.facecolor": "#111827",
        "axes.edgecolor": "#374151",
        "axes.labelcolor": "#d1d5db",
        "xtick.color": "#9ca3af",
        "ytick.color": "#9ca3af",
        "text.color": "#f9fafb",
        "grid.color": "#1f2937",
        "grid.linestyle": "--",
        "grid.alpha": 0.6,
        "font.family": "DejaVu Sans",
    }
)

# AQI category background bands (for plot overlays)
AQI_BANDS = [
    (0,   50,  "#22c55e", "Good"),
    (50,  100, "#eab308", "Moderate"),
    (100, 150, "#f97316", "Sensitive"),
    (150, 200, "#ef4444", "Unhealthy"),
    (200, 300, "#a855f7", "Very Unhealthy"),
    (300, 500, "#7f1d1d", "Hazardous"),
]


# ── AQI colour helper ─────────────────────────────────────────────────────────

def _aqi_color_for_value(val: float, parameter: str) -> str:
    aqi = concentration_to_aqi(val, parameter)
    if aqi is None:
        return "#6b7280"
    return get_category_color(aqi)


# ── Single-series forecast plot ───────────────────────────────────────────────


def plot_forecast(
    history_df: pd.DataFrame,
    forecast_df: pd.DataFrame,
    city: str,
    parameter: str,
    output_dir: str = "outputs/plots",
    n_history: int = 7 * 24,   # last 7 days
) -> str:
    """
    Plot historical AQI vs TimesFM forecast with AQI category bands.

    Args:
        history_df:  DataFrame with [datetime, value] columns.
        forecast_df: DataFrame with [datetime, predicted_value, lower_bound, upper_bound].
        city:        City name (used in title).
        parameter:   Pollutant code, e.g. 'pm25'.
        output_dir:  Directory to save the PNG.
        n_history:   Number of historical hours to show.

    Returns:
        Path to the saved PNG.
    """
    hist = history_df.sort_values("datetime").tail(n_history)
    pred = forecast_df.sort_values("datetime")

    fig, ax = plt.subplots(figsize=(14, 5), dpi=110)

    # AQI background bands
    for lo, hi, color, _ in AQI_BANDS:
        ax.axhspan(lo, hi, alpha=0.08, color=color, linewidth=0)

    # Confidence interval
    ax.fill_between(
        pred["datetime"], pred["lower_bound"], pred["upper_bound"],
        alpha=0.25, color="#f97316", label="90% interval",
    )

    # Historical line
    ax.plot(
        hist["datetime"], hist["value"],
        color="#60a5fa", linewidth=1.8, label="Observed", zorder=3,
    )

    # Forecast line
    ax.plot(
        pred["datetime"], pred["predicted_value"],
        color="#f97316", linewidth=2.0, linestyle="--", label="Forecast", zorder=4,
    )

    # Vertical boundary
    if not hist.empty and not pred.empty:
        ax.axvline(hist["datetime"].iloc[-1], color="#6b7280", linewidth=1, linestyle=":")

    ax.set_title(f"{city} — {parameter.upper()} Forecast", fontsize=14, fontweight="bold", pad=12)
    ax.set_xlabel("Date")
    ax.set_ylabel(f"{parameter.upper()} (µg/m³)")
    ax.xaxis.set_major_formatter(mdates.DateFormatter("%b %d"))
    ax.xaxis.set_major_locator(mdates.DayLocator(interval=1))
    plt.xticks(rotation=30)
    ax.legend(loc="upper left", fontsize=9)
    ax.grid(True, axis="y")
    plt.tight_layout()

    out_path = Path(output_dir) / f"{city.lower().replace(' ', '_')}_{parameter}_forecast.png"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    plt.savefig(out_path, bbox_inches="tight")
    plt.close()
    logger.info(f"Forecast plot saved → {out_path}")
    return str(out_path)


# ── Multi-city dashboard (Plotly) ─────────────────────────────────────────────


def plot_dashboard(
    history_df: pd.DataFrame,
    forecast_df: pd.DataFrame,
    parameter: str = "pm25",
    output_dir: str = "outputs/plots",
) -> str:
    """
    Interactive Plotly dashboard with one subplot per city.

    Args:
        history_df:  Long-format DataFrame with [datetime, city, parameter, value].
        forecast_df: Long-format DataFrame with [datetime, city, parameter, predicted_value, lower_bound, upper_bound].
        parameter:   Pollutant to plot.
        output_dir:  Directory to save the HTML.

    Returns:
        Path to the saved HTML file.
    """
    cities = sorted(history_df["city"].unique())
    n_cols = min(2, len(cities))
    n_rows = (len(cities) + n_cols - 1) // n_cols

    fig = make_subplots(
        rows=n_rows, cols=n_cols,
        subplot_titles=cities,
        vertical_spacing=0.12,
        horizontal_spacing=0.06,
    )

    for i, city in enumerate(cities):
        row, col = divmod(i, n_cols)
        row += 1
        col += 1

        hist = (
            history_df[(history_df["city"] == city) & (history_df["parameter"] == parameter)]
            .sort_values("datetime").tail(7 * 24)
        )
        pred = forecast_df[
            (forecast_df["city"] == city) & (forecast_df["parameter"] == parameter)
        ].sort_values("datetime")

        # Historical trace
        if not hist.empty:
            fig.add_trace(
                go.Scatter(
                    x=hist["datetime"], y=hist["value"],
                    mode="lines",
                    name=f"{city} – observed",
                    line={"color": "#60a5fa", "width": 1.5},
                    showlegend=(i == 0),
                ),
                row=row, col=col,
            )

        # Confidence band
        if not pred.empty and "lower_bound" in pred.columns:
            fig.add_trace(
                go.Scatter(
                    x=pd.concat([pred["datetime"], pred["datetime"][::-1]]),
                    y=pd.concat([pred["upper_bound"], pred["lower_bound"][::-1]]),
                    fill="toself",
                    fillcolor="rgba(249,115,22,0.15)",
                    line={"color": "rgba(255,255,255,0)"},
                    name="90% CI",
                    showlegend=(i == 0),
                ),
                row=row, col=col,
            )

        # Forecast trace
        if not pred.empty:
            fig.add_trace(
                go.Scatter(
                    x=pred["datetime"], y=pred["predicted_value"],
                    mode="lines",
                    name=f"{city} – forecast",
                    line={"color": "#f97316", "width": 2, "dash": "dash"},
                    showlegend=(i == 0),
                ),
                row=row, col=col,
            )

    fig.update_layout(
        title=f"{parameter.upper()} Forecast Dashboard",
        height=380 * n_rows,
        template="plotly_dark",
        paper_bgcolor="#0b1120",
        plot_bgcolor="#111827",
        font={"color": "#d1d5db"},
    )

    out_path = Path(output_dir) / f"{parameter}_dashboard.html"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    fig.write_html(str(out_path))
    logger.info(f"Dashboard saved → {out_path}")
    return str(out_path)


# ── Metrics bar chart ─────────────────────────────────────────────────────────


def plot_metrics(metrics_df: pd.DataFrame, output_dir: str = "outputs/plots") -> str:
    """
    Bar chart comparing MAE / RMSE / sMAPE per city × pollutant.
    Returns path to saved PNG.
    """
    if metrics_df.empty:
        logger.warning("Empty metrics DataFrame — nothing to plot.")
        return ""

    metrics_df = metrics_df.copy()
    metrics_df["series"] = metrics_df["city"] + " / " + metrics_df["parameter"]

    fig, axes = plt.subplots(1, 3, figsize=(15, 5), dpi=100)
    for ax, metric in zip(axes, ["MAE", "RMSE", "sMAPE"]):
        bars = ax.barh(metrics_df["series"], metrics_df[metric], color="#60a5fa")
        ax.set_xlabel(metric)
        ax.set_title(metric, fontweight="bold")
        ax.invert_yaxis()

    plt.suptitle("Forecast Accuracy by City × Pollutant", fontsize=13, fontweight="bold")
    plt.tight_layout()

    out_path = Path(output_dir) / "metrics.png"
    out_path.parent.mkdir(parents=True, exist_ok=True)
    plt.savefig(out_path, bbox_inches="tight")
    plt.close()
    logger.info(f"Metrics plot saved → {out_path}")
    return str(out_path)
