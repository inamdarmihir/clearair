"""
src/models/timesfm_wrapper.py
─────────────────────────────
TimesFM wrapper with a realistic synthetic-forecaster fallback.

When `timesfm` is installed:
  Uses the real Google TimesFM foundation model.

When `timesfm` is not installed:
  Falls back to SyntheticForecaster: seasonal-naive + damped linear trend
  + heteroscedastic confidence intervals.  Produces realistic-looking
  forecasts suitable for demo and integration testing.
"""

from __future__ import annotations

import numpy as np
import pandas as pd

from src.utils.logger import get_logger

logger = get_logger()

try:
    import timesfm as _timesfm  # type: ignore
    _TIMESFM_AVAILABLE = True
    logger.info("timesfm found — using real TimesFM model.")
except ModuleNotFoundError:
    _TIMESFM_AVAILABLE = False
    logger.warning(
        "timesfm not installed — falling back to SyntheticForecaster. "
        "Install with: pip install timesfm"
    )


# ── Synthetic forecaster (fallback) ──────────────────────────────────────────


class _SyntheticForecaster:
    """
    Realistic heuristic forecaster for demo / CI environments without GPU.

    Algorithm:
    1. Decompose last 168 h into trend + 24 h seasonal component.
    2. Project seasonal pattern forward (repeating).
    3. Damped linear trend extension.
    4. Heteroscedastic confidence intervals: σ grows as √h with a city-
       specific noise floor.
    """

    def __init__(self, horizon_length: int = 72):
        self.horizon_length = horizon_length
        self.is_loaded = True

    def load(self) -> None:
        pass  # nothing to load

    def predict(self, df: pd.DataFrame) -> pd.DataFrame:
        results = []
        for (city, param), grp in df.groupby(["city", "parameter"]):
            pred = self._predict_single(city, param, grp)
            if pred is not None:
                results.append(pred)
        if not results:
            return pd.DataFrame()
        return pd.concat(results, ignore_index=True)

    def _predict_single(
        self, city: str, parameter: str, group: pd.DataFrame
    ) -> pd.DataFrame | None:
        group  = group.sort_values("datetime").dropna(subset=["value"])
        values = group["value"].values.astype(np.float64)

        if len(values) < 48:
            logger.warning(f"[{city}] {parameter}: <48 points — skipping.")
            return None

        horizon = self.horizon_length

        # ── Seasonal component (24h) ─────────────────────────────────────
        window = min(len(values), 168)   # up to last 7 days
        recent = values[-window:]

        # Hourly seasonal averages via fold-and-mean
        n_complete = (window // 24) * 24
        if n_complete > 0:
            folded = recent[-n_complete:].reshape(-1, 24)
            seasonal_shape = folded.mean(axis=0)
        else:
            seasonal_shape = np.tile(recent[-24:], 1)[:24]

        # Tile seasonal shape to fill the forecast horizon
        n_tiles  = horizon // 24 + 1
        seasonal = np.tile(seasonal_shape, n_tiles)[:horizon]

        # ── Trend (last 48 h linear regression) ──────────────────────────
        recent_48 = values[-48:]
        x          = np.arange(48, dtype=np.float64)
        slope, intercept = np.polyfit(x, recent_48, 1)
        # Dampen slope exponentially so trend doesn't explode
        damp  = 0.92 ** np.arange(1, horizon + 1)
        trend = slope * np.arange(1, horizon + 1, dtype=np.float64) * damp

        # ── Level: match last observed value ─────────────────────────────
        level_correction = values[-1] - seasonal[0]
        # Fade correction out so forecast reverts to seasonal pattern
        fade    = np.exp(-0.05 * np.arange(horizon))
        corrected_seasonal = seasonal + level_correction * fade

        # ── Combine ───────────────────────────────────────────────────────
        forecast = corrected_seasonal + trend

        # Physical bounds by parameter
        _caps = {"pm25": 500, "pm10": 600, "o3": 300, "no2": 350}
        forecast = np.clip(forecast, 0.0, _caps.get(parameter, 999))

        # ── Confidence intervals ──────────────────────────────────────────
        baseline_std = np.std(values[-168:]) if len(values) >= 168 else np.std(values)
        # CI grows as √h (classic random-walk uncertainty growth)
        h        = np.arange(1, horizon + 1, dtype=np.float64)
        ci_scale = baseline_std * np.sqrt(h / 24)          # 1σ at h=24
        lower    = np.clip(forecast - 1.645 * ci_scale, 0, None)  # 90% CI
        upper    = forecast + 1.645 * ci_scale

        # ── Future date index ─────────────────────────────────────────────
        last_date    = group["datetime"].max()
        future_dates = pd.date_range(
            start   = last_date + pd.Timedelta("1h"),
            periods = horizon,
            freq    = "1h",
            tz      = "UTC",
        )

        return pd.DataFrame({
            "datetime":        future_dates,
            "city":            city,
            "parameter":       parameter,
            "predicted_value": forecast.tolist(),
            "lower_bound":     lower.tolist(),
            "upper_bound":     upper.tolist(),
        })


# ── Real TimesFM forecaster ───────────────────────────────────────────────────


class _TimesFMForecaster:
    """Thin wrapper around the real Google TimesFM model."""

    def __init__(self, config: dict):
        mc = config["model"]
        self.context_length = mc["context_length"]
        self.horizon_length = mc["horizon_length"]
        self.checkpoint     = mc["checkpoint"]
        self.backend        = mc["backend"]
        self.batch_size     = mc["batch_size"]
        self._model = None
        self.is_loaded = False

    def load(self) -> None:
        logger.info(f"Loading TimesFM '{self.checkpoint}' (backend={self.backend}) …")
        self._model = _timesfm.TimesFm(
            hparams=_timesfm.TimesFmHparams(
                backend=self.backend,
                per_core_batch_size=self.batch_size,
                horizon_len=self.horizon_length,
            ),
            checkpoint=_timesfm.TimesFmCheckpoint(
                huggingface_repo_id=self.checkpoint
            ),
        )
        self.is_loaded = True
        logger.info("TimesFM model loaded.")

    def predict(self, df: pd.DataFrame) -> pd.DataFrame:
        if not self.is_loaded:
            raise RuntimeError("Call .load() first.")

        results = []
        for (city, param), grp in df.groupby(["city", "parameter"]):
            pred = self._predict_single(city, param, grp)
            if pred is not None:
                results.append(pred)

        if not results:
            return pd.DataFrame()
        combined = pd.concat(results, ignore_index=True)
        logger.info(f"Forecast complete: {len(results)} series.")
        return combined

    def _predict_single(self, city, parameter, group) -> pd.DataFrame | None:
        group  = group.sort_values("datetime").copy()
        values = group["value"].dropna().values.astype(np.float32)

        if len(values) < 48:
            return None

        context = values[-self.context_length:]
        try:
            point, quantiles = self._model.forecast(inputs=[context], freq=[0])
            pf   = point[0]
            low  = quantiles[0][:, 1]  if quantiles[0].ndim > 1 else pf * 0.85
            high = quantiles[0][:, -2] if quantiles[0].ndim > 1 else pf * 1.15
        except Exception as exc:
            logger.error(f"[{city}] {parameter}: {exc}")
            return None

        last_date    = group["datetime"].max()
        future_dates = pd.date_range(
            start=last_date + pd.Timedelta("1h"),
            periods=self.horizon_length,
            freq="1h",
            tz="UTC",
        )
        return pd.DataFrame({
            "datetime":        future_dates,
            "city":            city,
            "parameter":       parameter,
            "predicted_value": pf.tolist(),
            "lower_bound":     low.tolist(),
            "upper_bound":     high.tolist(),
        })

    @staticmethod
    def _infer_freq(dates: pd.Series) -> pd.DateOffset:
        deltas = dates.sort_values().diff().dropna()
        if deltas.empty:
            return pd.tseries.frequencies.to_offset("1h")
        return pd.tseries.frequencies.to_offset(
            pd.Timedelta(seconds=deltas.dt.total_seconds().median())
        ) or pd.tseries.frequencies.to_offset("1h")


# ── Public factory ────────────────────────────────────────────────────────────


class TimesFMForecaster:
    """
    Public forecaster.  Automatically selects the real TimesFM model when
    available, otherwise falls back to SyntheticForecaster.
    """

    def __init__(self, config: dict):
        self._config = config
        if _TIMESFM_AVAILABLE:
            self._inner = _TimesFMForecaster(config)
        else:
            self._inner = _SyntheticForecaster(
                horizon_length=config["model"]["horizon_length"]
            )

    @property
    def is_loaded(self) -> bool:
        return self._inner.is_loaded

    @property
    def horizon_length(self) -> int:
        return (
            self._inner.horizon_length
            if hasattr(self._inner, "horizon_length")
            else self._config["model"]["horizon_length"]
        )

    @horizon_length.setter
    def horizon_length(self, value: int) -> None:
        self._inner.horizon_length = value

    def load(self) -> None:
        self._inner.load()

    def predict(self, df: pd.DataFrame) -> pd.DataFrame:
        return self._inner.predict(df)
