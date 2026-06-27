'use client'

import { useState, useEffect } from 'react'
import { getCities, getCurrentAQI, getForecast, getComparison } from '@/lib/api'
import type {
  City,
  CurrentAQIResponse,
  ForecastResponse,
  ComparisonResponse,
} from '@/lib/types'
import { getAQIColor, formatPollutant } from '@/lib/aqi'
import AQIGauge from '@/components/AQIGauge'
import ForecastChart from '@/components/ForecastChart'
import PollutantTabs from '@/components/PollutantTabs'
import HealthAdvisory from '@/components/HealthAdvisory'
import CityComparisonGrid from '@/components/CityComparisonGrid'
import MetricsRow from '@/components/MetricsRow'
import { MapPin, AlertCircle } from 'lucide-react'

// ── Types ──────────────────────────────────────────────────────────────────────

type TabId = 'forecast' | 'compare' | 'health'

const TABS: { id: TabId; label: string }[] = [
  { id: 'forecast',  label: '📈 Forecast'         },
  { id: 'compare',   label: '🏙️ City Comparison'  },
  { id: 'health',    label: '🏥 Health Advisory'   },
]

// ── Skeleton helpers ───────────────────────────────────────────────────────────

function PulsedBox({ h, w }: { h: number | string; w?: number | string }) {
  return (
    <div
      className="rounded-lg animate-pulse"
      style={{
        height: h,
        width: w ?? '100%',
        backgroundColor: '#1f2937',
      }}
    />
  )
}

function ErrorBanner({ message }: { message: string }) {
  return (
    <div
      className="flex items-center gap-2 p-5 rounded-xl text-red-400 text-sm"
      style={{ backgroundColor: '#111827', border: '1px solid #1f2937' }}
    >
      <AlertCircle size={16} className="flex-shrink-0" aria-hidden />
      {message}
    </div>
  )
}

// ── Page ───────────────────────────────────────────────────────────────────────

export default function HomePage() {
  // ── State ────────────────────────────────────────────────────────────────────

  const [cities,          setCities]          = useState<City[]>([])
  const [selectedCity,    setSelectedCity]    = useState<string>('')
  const [selectedPoll,    setSelectedPoll]    = useState<string>('pm25')
  const [activeTab,       setActiveTab]       = useState<TabId>('forecast')

  const [currentData,     setCurrentData]     = useState<CurrentAQIResponse | null>(null)
  const [forecastData,    setForecastData]    = useState<ForecastResponse    | null>(null)
  const [compareData,     setCompareData]     = useState<ComparisonResponse  | null>(null)

  const [loadingCities,   setLoadingCities]   = useState(true)
  const [loadingCurrent,  setLoadingCurrent]  = useState(false)
  const [loadingForecast, setLoadingForecast] = useState(false)
  const [loadingCompare,  setLoadingCompare]  = useState(false)

  const [errCities,   setErrCities]   = useState<string | null>(null)
  const [errCurrent,  setErrCurrent]  = useState<string | null>(null)
  const [errForecast, setErrForecast] = useState<string | null>(null)
  const [errCompare,  setErrCompare]  = useState<string | null>(null)

  // ── Effects ──────────────────────────────────────────────────────────────────

  // 1. Load city list once
  useEffect(() => {
    setLoadingCities(true)
    getCities()
      .then(data => {
        setCities(data.cities)
        if (data.cities.length > 0) setSelectedCity(data.cities[0].id)
      })
      .catch(e => setErrCities(e instanceof Error ? e.message : 'Failed to load cities'))
      .finally(() => setLoadingCities(false))
  }, [])

  // 2. Current AQI whenever city changes
  useEffect(() => {
    if (!selectedCity) return
    setLoadingCurrent(true)
    setErrCurrent(null)
    setCurrentData(null)
    getCurrentAQI(selectedCity)
      .then(setCurrentData)
      .catch(e => setErrCurrent(e instanceof Error ? e.message : 'Failed to load current AQI'))
      .finally(() => setLoadingCurrent(false))
  }, [selectedCity])

  // 3. Forecast whenever city or pollutant changes
  useEffect(() => {
    if (!selectedCity) return
    setLoadingForecast(true)
    setErrForecast(null)
    setForecastData(null)
    getForecast(selectedCity, selectedPoll, 72)
      .then(setForecastData)
      .catch(e => setErrForecast(e instanceof Error ? e.message : 'Failed to load forecast'))
      .finally(() => setLoadingForecast(false))
  }, [selectedCity, selectedPoll])

  // 4. Comparison data — only when the compare tab is active
  useEffect(() => {
    if (activeTab !== 'compare' || cities.length === 0) return
    setLoadingCompare(true)
    setErrCompare(null)
    setCompareData(null)
    getComparison(cities.map(c => c.id), selectedPoll)
      .then(setCompareData)
      .catch(e => setErrCompare(e instanceof Error ? e.message : 'Failed to load comparison'))
      .finally(() => setLoadingCompare(false))
  }, [activeTab, cities, selectedPoll])

  // ── Derived values ────────────────────────────────────────────────────────────

  const aqi      = currentData?.overall_aqi  ?? 0
  const category = currentData?.category     ?? '—'
  const aqiColor = getAQIColor(aqi)

  // ── Render ────────────────────────────────────────────────────────────────────

  return (
    <main
      className="min-h-screen pt-16"
      style={{ backgroundColor: '#0b1120' }}
    >
      <div className="max-w-7xl mx-auto px-4 sm:px-6 py-8 space-y-8">

        {/* ═══════════════════════════════════════════════════════════════════════
            HERO — city picker + live AQI summary
        ═══════════════════════════════════════════════════════════════════════ */}
        <section className="space-y-6">
          <div className="flex flex-col lg:flex-row gap-8 items-start">

            {/* ── City selector ─────────────────────────────────────────────── */}
            <div className="flex-shrink-0 w-full lg:w-64">
              <label
                htmlFor="city-select"
                className="flex items-center gap-1.5 text-sm text-gray-400 mb-2"
              >
                <MapPin size={14} aria-hidden />
                Select City
              </label>

              {loadingCities ? (
                <PulsedBox h={40} w={192} />
              ) : errCities ? (
                <p className="text-red-400 text-sm flex items-center gap-1.5">
                  <AlertCircle size={14} aria-hidden />
                  {errCities}
                </p>
              ) : (
                <select
                  id="city-select"
                  value={selectedCity}
                  onChange={e => setSelectedCity(e.target.value)}
                  className="w-full rounded-lg border border-gray-700 px-3 py-2.5 text-sm text-white focus:outline-none focus:ring-2 focus:ring-blue-500 transition-shadow"
                  style={{ backgroundColor: '#1f2937' }}
                >
                  {cities.map(c => (
                    <option key={c.id} value={c.id}>
                      {c.name}, {c.country}
                    </option>
                  ))}
                </select>
              )}
            </div>

            {/* ── AQI summary ───────────────────────────────────────────────── */}
            <div className="flex-1">
              {loadingCurrent && (
                <div className="flex gap-6 items-center">
                  <PulsedBox h={160} w={160} />
                  <div className="space-y-3">
                    <PulsedBox h={52} w={96} />
                    <PulsedBox h={18} w={128} />
                    <PulsedBox h={28} w={104} />
                  </div>
                </div>
              )}

              {!loadingCurrent && errCurrent && (
                <ErrorBanner message={errCurrent} />
              )}

              {!loadingCurrent && !errCurrent && currentData && (
                <div className="flex flex-wrap gap-6 items-center">
                  <AQIGauge aqi={aqi} category={category} size={160} />

                  <div>
                    <div
                      className="text-6xl font-extrabold leading-none tabular-nums"
                      style={{ color: aqiColor }}
                    >
                      {aqi}
                    </div>
                    <div className="text-sm text-gray-500 mt-1">
                      Air Quality Index
                    </div>

                    <span
                      className="inline-block mt-3 px-3 py-1 rounded-full text-xs font-bold"
                      style={{
                        color: aqiColor,
                        backgroundColor: `${aqiColor}1c`,
                        border: `1px solid ${aqiColor}45`,
                      }}
                    >
                      {category}
                    </span>

                    {currentData.dominant_pollutant && (
                      <p className="text-xs text-gray-600 mt-2.5">
                        Dominant:{' '}
                        <span className="text-gray-300 font-medium">
                          {formatPollutant(currentData.dominant_pollutant)}
                        </span>
                      </p>
                    )}

                    <p className="text-xs text-gray-600 mt-1">
                      Updated:{' '}
                      <span className="text-gray-400">
                        {new Date(currentData.timestamp).toLocaleString('en-US', {
                          month: 'short',
                          day: 'numeric',
                          hour: '2-digit',
                          minute: '2-digit',
                        })}
                      </span>
                    </p>
                  </div>
                </div>
              )}
            </div>
          </div>

          {/* ── Pollutant tabs ─────────────────────────────────────────────── */}
          {currentData && (
            <PollutantTabs
              pollutants={currentData.pollutants}
              selected={selectedPoll}
              onSelect={setSelectedPoll}
            />
          )}
          {loadingCurrent && (
            <div className="flex gap-2">
              {[100, 120, 100, 100].map((w, i) => (
                <PulsedBox key={i} h={44} w={w} />
              ))}
            </div>
          )}
        </section>

        {/* ═══════════════════════════════════════════════════════════════════════
            TAB BAR
        ═══════════════════════════════════════════════════════════════════════ */}
        <div
          className="flex border-b"
          style={{ borderColor: '#1f2937' }}
          role="tablist"
          aria-label="Dashboard sections"
        >
          {TABS.map(tab => (
            <button
              key={tab.id}
              role="tab"
              aria-selected={activeTab === tab.id}
              aria-controls={`panel-${tab.id}`}
              onClick={() => setActiveTab(tab.id)}
              className={`relative px-5 py-3 text-sm font-medium transition-colors ${
                activeTab === tab.id
                  ? 'text-white'
                  : 'text-gray-500 hover:text-gray-300'
              }`}
            >
              {tab.label}
              {activeTab === tab.id && (
                <span
                  className="absolute bottom-0 left-0 right-0 h-0.5"
                  style={{ backgroundColor: '#3b82f6' }}
                  aria-hidden
                />
              )}
            </button>
          ))}
        </div>

        {/* ═══════════════════════════════════════════════════════════════════════
            TAB PANELS
        ═══════════════════════════════════════════════════════════════════════ */}

        {/* ── Forecast ─────────────────────────────────────────────────────── */}
        <section
          id="panel-forecast"
          role="tabpanel"
          aria-labelledby="tab-forecast"
          hidden={activeTab !== 'forecast'}
          className="space-y-4"
        >
          {loadingForecast && <PulsedBox h={420} />}
          {!loadingForecast && errForecast && <ErrorBanner message={errForecast} />}
          {!loadingForecast && !errForecast && forecastData && (
            <>
              <ForecastChart
                history={forecastData.history}
                forecast={forecastData.forecast}
                pollutant={selectedPoll}
                unit={forecastData.unit}
                city={forecastData.city}
              />
              <MetricsRow
                mae={forecastData.metrics.mae}
                rmse={forecastData.metrics.rmse}
                smape={forecastData.metrics.smape}
              />
            </>
          )}
          {!loadingForecast && !errForecast && !forecastData && selectedCity && (
            <PulsedBox h={420} />
          )}
        </section>

        {/* ── City Comparison ───────────────────────────────────────────────── */}
        <section
          id="panel-compare"
          role="tabpanel"
          aria-labelledby="tab-compare"
          hidden={activeTab !== 'compare'}
        >
          {loadingCompare && (
            <div className="grid grid-cols-1 md:grid-cols-3 gap-4">
              <PulsedBox h={220} />
              <PulsedBox h={220} />
              <PulsedBox h={220} />
            </div>
          )}
          {!loadingCompare && errCompare && <ErrorBanner message={errCompare} />}
          {!loadingCompare && !errCompare && compareData && (
            <CityComparisonGrid cities={compareData.cities} />
          )}
        </section>

        {/* ── Health Advisory ───────────────────────────────────────────────── */}
        <section
          id="panel-health"
          role="tabpanel"
          aria-labelledby="tab-health"
          hidden={activeTab !== 'health'}
        >
          {loadingCurrent && <PulsedBox h={320} />}
          {!loadingCurrent && errCurrent && <ErrorBanner message={errCurrent} />}
          {!loadingCurrent && !errCurrent && currentData && (
            <HealthAdvisory
              health={currentData.health}
              category={currentData.category}
            />
          )}
        </section>

      </div>
    </main>
  )
}
