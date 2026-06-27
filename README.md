# 🌬️ ClearAir — Urban Air Quality Forecasting Platform

> **AI-powered 72-hour AQI forecasting for 10 major world cities, powered by Google TimesFM**

ClearAir is a full-stack, end-to-end time-series forecasting project that predicts PM2.5, PM10, O₃, and NO₂ concentrations using Google's [TimesFM](https://github.com/google-research/timesfm) foundation model. It ships a FastAPI backend, a Next.js 14 dark-theme dashboard, and a rich feature engineering pipeline with 69 features per series.

---

## Screenshots

### Dashboard — New York (Good)
![ClearAir dashboard showing New York AQI 26 Good with SVG arc gauge, pollutant tabs, and 72-hour PM2.5 forecast chart](docs/screenshots/01_dashboard_newyork.webp)

### Forecast Chart + Model Performance Metrics
![PM2.5 forecast chart with historical blue line, dashed orange forecast, 95% confidence band, and MAE/RMSE/sMAPE stat cards](docs/screenshots/02_forecast_chart_metrics.webp)

### Delhi — Unhealthy AQI (153)
![ClearAir dashboard showing Delhi AQI 153 Unhealthy in red with pollutant breakdown tabs](docs/screenshots/03_delhi_unhealthy.webp)

### Health Advisory
![Health Advisory panel showing High risk level, Sensitive Groups Affected warning, and bulleted outdoor activity recommendations](docs/screenshots/04_health_advisory.webp)

### City Comparison Grid
![City comparison grid showing all 10 cities: New York 26 Good, Delhi 153 Unhealthy, Beijing 141 Sensitive with 24h trend arrows and forecast peaks](docs/screenshots/05_city_comparison.webp)

### Beijing Forecast — Unhealthy for Sensitive Groups (141)
![Beijing PM2.5 forecast chart with orange AQI gauge, pollution episode spikes in history, and widening confidence band](docs/screenshots/06_beijing_forecast.webp)

---

## Architecture

```
┌──────────────────────────────────────────────────────────────┐
│  Next.js 14 Frontend  (port 3000)                            │
│  ┌─────────────┐  ┌──────────────┐  ┌──────────────────┐    │
│  │  AQI Gauge  │  │ ForecastChart│  │ City Comparison  │    │
│  │  SVG arc    │  │ Recharts CI  │  │ 10-city grid     │    │
│  └─────────────┘  └──────────────┘  └──────────────────┘    │
│  ┌─────────────────────────────────────────────────────┐     │
│  │  Health Advisory  ·  Pollutant Tabs  ·  MetricsRow  │     │
│  └─────────────────────────────────────────────────────┘     │
└──────────────────────────┬───────────────────────────────────┘
                           │ HTTP / JSON
┌──────────────────────────▼───────────────────────────────────┐
│  FastAPI  (port 8000)                                        │
│  GET /api/cities  ·  /api/current/{city}                     │
│  GET /api/forecast/{city}?pollutant=pm25&hours=72            │
│  GET /api/compare?cities=delhi,beijing,new-york              │
└──────────────────────────┬───────────────────────────────────┘
                           │
┌──────────────────────────▼───────────────────────────────────┐
│  Python ML Pipeline                                          │
│  ┌──────────┐  ┌──────────┐  ┌─────────────────────────┐    │
│  │ Fetcher  │  │ Cleaner  │  │  Feature Engineer       │    │
│  │ OpenAQ   │  │ IQR cap  │  │  69 features / series   │    │
│  │ Open-Met │  │ hourly   │  │  lags·rolling·cyclical  │    │
│  │ Synthetic│  │ reindex  │  │  weather·AQI·momentum   │    │
│  └──────────┘  └──────────┘  └─────────────────────────┘    │
│  ┌───────────────────────────────────────────────────────┐   │
│  │  TimesFMForecaster (real model) / SyntheticForecaster │   │
│  │  72h point forecast + 90% confidence intervals        │   │
│  └───────────────────────────────────────────────────────┘   │
└──────────────────────────────────────────────────────────────┘
```

---

## Feature Engineering (69 features per series)

| Group | Features |
|---|---|
| **Temporal** | hour, day_of_week, month, quarter, day_of_year, week_of_year |
| **Binary flags** | is_weekend, is_rush_hour (7–9h, 17–19h), is_night, is_business_hour |
| **Cyclical** | sin/cos of hour (24h), dow (7d), month (12m), day-of-year (365d) |
| **Lag** | 1h, 2h, 3h, 6h, 12h, 24h, 48h, 72h, 168h (1 week back) |
| **Rolling** | mean/std/max/min over 3h, 6h, 12h, 24h, 48h, 168h windows |
| **EWMA** | exponential weighted mean at span 6h, 12h, 24h |
| **Momentum** | Δ1h, Δ3h, Δ24h, pct_change_24h, acceleration (2nd diff) |
| **AQI encoding** | EPA AQI formula → integer AQI + ordinal category (0–5) |
| **Scaled value** | min-max normalised value within city-pollutant group |
| **Weather** | temp², temp×wind (dispersion proxy), humidex, wind_calm, is_raining |
| **Pollutant OHE** | is_pm25, is_pm10, is_o3, is_no2 |

---

## Cities & Data

10 cities out of the box — city-specific pollution baselines, diurnal rush-hour peaks, weekly patterns, seasonal drift, and AR(1) correlated noise:

| City | Typical PM2.5 | AQI Range |
|---|---|---|
| Sydney | 7 µg/m³ | 🟢 Good |
| Tokyo | 11.5 µg/m³ | 🟢 Good |
| New York | 11 µg/m³ | 🟢 Good |
| London | 12 µg/m³ | 🟢 Good |
| Chicago | 13 µg/m³ | 🟢 Good |
| Paris | 14 µg/m³ | 🟢 Good |
| Los Angeles | 17 µg/m³ | 🟡 Moderate |
| Mexico City | 23 µg/m³ | 🟡 Moderate |
| Beijing | 72 µg/m³ | 🟠 Unhealthy for Sensitive |
| Delhi | 115 µg/m³ | 🔴 Unhealthy |

**Live data**: Set `openaq.api_key` in `config/config.yaml` to pull real hourly readings from the [OpenAQ v3 API](https://docs.openaq.org/). Without a key the pipeline uses realistic synthetic data.

**Weather features**: [Open-Meteo](https://open-meteo.com/) (free, no key needed) merges hourly temperature, humidity, wind speed, and precipitation automatically.

---

## Quick Start

### Prerequisites

- Python 3.12+
- Node.js 18+

### 1. Install Python dependencies

```bash
pip install -r requirements.txt
```

> **GPU / real TimesFM**: install `timesfm` separately — the wrapper auto-detects it:
> ```bash
> pip install timesfm   # requires JAX or PyTorch
> ```
> Without `timesfm`, a realistic synthetic forecaster (seasonal naive + damped trend + growing CI) runs automatically.

### 2. Start the API server

```bash
python -m uvicorn src.api.server:app --host 0.0.0.0 --port 8000
# or: python main.py --serve
```

The server starts in ~2 seconds, generates synthetic AQI data, and begins serving forecasts at `http://localhost:8000`.

### 3. Start the Next.js frontend

```bash
cd frontend
npm install
npm run dev        # http://localhost:3000
```

### 4. Batch pipeline (no server)

```bash
# All cities, all pollutants → outputs/
python main.py

# Single city / pollutant
python main.py --cities delhi beijing --pollutant pm25

# Skip feature engineering (faster)
python main.py --no-features
```

---

## API Reference

All endpoints return JSON. CORS is open (`*`) — tighten in production.

| Method | Path | Description |
|---|---|---|
| `GET` | `/health` | Liveness + model status |
| `GET` | `/api/cities` | List of 10 configured cities |
| `GET` | `/api/current/{city_id}` | Latest AQI + health advisory |
| `GET` | `/api/forecast/{city_id}` | 72h forecast with CI + metrics |
| `GET` | `/api/compare` | Multi-city snapshot |

**Forecast query params**: `?pollutant=pm25&hours=72` (pollutant: pm25 · pm10 · o3 · no2, hours: 1–168)

---

## Project Structure

```
clearair/
├── config/
│   └── config.yaml                 # Cities, pollutants, model, API settings
├── src/
│   ├── data/
│   │   ├── fetcher.py              # OpenAQ v3 + Open-Meteo, synthetic fallback
│   │   ├── cleaner.py              # IQR outlier removal, hourly reindex, gap fill
│   │   ├── feature_engineer.py     # 69 features per (city, pollutant) series
│   │   ├── synthetic_data.py       # Realistic demo data generator
│   │   └── streaming_pipeline.py   # Continuous polling + rolling forecast
│   ├── models/
│   │   ├── timesfm_wrapper.py      # TimesFM ↔ SyntheticForecaster factory
│   │   └── evaluator.py            # MAE, RMSE, MAPE, sMAPE, skill score
│   ├── api/
│   │   └── server.py               # FastAPI: cities / current / forecast / compare
│   ├── visualization/
│   │   └── plotter.py              # Matplotlib + Plotly batch charts
│   └── utils/
│       ├── aqi.py                  # EPA AQI formula, categories, health recs
│       ├── config.py               # YAML loader
│       └── logger.py               # Loguru setup
├── frontend/                       # Next.js 14 app
│   └── src/
│       ├── app/
│       │   ├── page.tsx            # Main dashboard (city selector, tabs)
│       │   └── layout.tsx          # Root layout + Navbar
│       ├── components/
│       │   ├── AQIGauge.tsx        # SVG arc ring, animated, color-coded
│       │   ├── ForecastChart.tsx   # Recharts: history + forecast + CI band
│       │   ├── PollutantTabs.tsx   # PM2.5 / PM10 / O₃ / NO₂ selector
│       │   ├── HealthAdvisory.tsx  # Risk level + recommendations
│       │   ├── CityComparisonGrid.tsx  # 10-city card grid with trends
│       │   └── MetricsRow.tsx      # MAE / RMSE / sMAPE stat cards
│       └── lib/
│           ├── api.ts              # Typed fetch client → FastAPI
│           ├── aqi.ts              # Color thresholds, category labels
│           └── types.ts            # Full TypeScript interface set
├── tests/
│   ├── test_aqi.py                 # AQI formula + category tests
│   ├── test_cleaner.py             # Cleaning pipeline tests
│   ├── test_evaluator.py           # Metric function tests
│   └── test_features.py            # Feature engineering tests
├── docs/
│   └── screenshots/                # UI screenshots (used in this README)
├── main.py                         # CLI entry point
└── requirements.txt
```

---

## Tests

```bash
pytest tests/ -v
# 61 passed
```

---

## AQI Reference

| AQI | Category | Who is affected |
|---|---|---|
| 0–50 | 🟢 Good | Nobody |
| 51–100 | 🟡 Moderate | Unusually sensitive individuals |
| 101–150 | 🟠 Unhealthy for Sensitive Groups | Heart/lung disease, elderly, children |
| 151–200 | 🔴 Unhealthy | Everyone; sensitive groups more severely |
| 201–300 | 🟣 Very Unhealthy | Everyone — serious health effects |
| 301–500 | ⚫ Hazardous | Health emergency; everyone affected |

AQI values are computed using the [US EPA linear interpolation formula](https://www.airnow.gov/aqi/aqi-basics/) applied to raw µg/m³ concentrations.

---

## Tech Stack

| Layer | Technology |
|---|---|
| Forecasting | [Google TimesFM](https://github.com/google-research/timesfm) 1.0-200M |
| API | [FastAPI](https://fastapi.tiangolo.com/) + Uvicorn |
| Frontend | [Next.js 14](https://nextjs.org/) · TypeScript · Tailwind CSS |
| Charts | [Recharts](https://recharts.org/) |
| Icons | [Lucide React](https://lucide.dev/) |
| Air quality data | [OpenAQ v3](https://docs.openaq.org/) (free API key) |
| Weather data | [Open-Meteo](https://open-meteo.com/) (free, no key) |
| Data | Pandas 2 · NumPy |
| Testing | pytest · 61 tests |
