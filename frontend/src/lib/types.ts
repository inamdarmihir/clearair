// ── City ──────────────────────────────────────────────────────────────────────

export interface City {
  id: string
  name: string
  country: string
  lat: number
  lon: number
}

export interface CitiesResponse {
  cities: City[]
}

// ── Current AQI ────────────────────────────────────────────────────────────────

export interface PollutantData {
  value: number
  unit: string
  aqi: number
}

export interface HealthInfo {
  risk_level: string
  sensitive_groups: boolean
  recommendations: string[]
}

export interface CurrentAQIResponse {
  city: string
  city_id: string
  timestamp: string
  pollutants: Record<string, PollutantData>
  overall_aqi: number
  category: string
  dominant_pollutant: string
  health: HealthInfo
}

// ── Forecast ───────────────────────────────────────────────────────────────────

export interface HistoryPoint {
  datetime: string
  value: number
}

export interface ForecastPoint {
  datetime: string
  value: number
  lower: number
  upper: number
}

export interface ForecastMetrics {
  mae: number
  rmse: number
  smape: number
}

export interface ForecastResponse {
  city: string
  city_id: string
  pollutant: string
  unit: string
  generated_at: string
  history: HistoryPoint[]
  forecast: ForecastPoint[]
  current_aqi: number
  current_category: string
  metrics: ForecastMetrics
}

// ── Comparison ────────────────────────────────────────────────────────────────

export interface ComparisonCity {
  city_id: string
  city: string
  current_aqi: number
  category: string
  trend_24h: number
  forecast_peak: number
  forecast_peak_at: string
}

export interface ComparisonResponse {
  pollutant: string
  cities: ComparisonCity[]
}

// ── Health ────────────────────────────────────────────────────────────────────

export interface HealthStatus {
  status: string
  model_loaded: boolean
  cache_entries: number
}
