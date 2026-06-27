import { TrendingUp, TrendingDown, Minus } from 'lucide-react'
import type { ComparisonCity } from '@/lib/types'
import { getAQIColor } from '@/lib/aqi'

interface Props {
  cities: ComparisonCity[]
}

function formatPeakAt(dt: string): string {
  return new Date(dt).toLocaleString('en-US', {
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    hour12: true,
  })
}

export default function CityComparisonGrid({ cities }: Props) {
  if (cities.length === 0) {
    return (
      <p className="text-center text-gray-500 py-16">
        No comparison data available.
      </p>
    )
  }

  return (
    <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
      {cities.map(city => {
        const color = getAQIColor(city.current_aqi)
        const trend = city.trend_24h
        const trendAbs = Math.abs(trend).toFixed(1)
        const isNeutral = trend === 0
        const isWorse = trend > 0 // positive trend_24h = AQI went up = worse

        return (
          <article
            key={city.city_id}
            className="rounded-xl p-5 flex flex-col gap-4"
            style={{
              backgroundColor: '#111827',
              border: '1px solid #1f2937',
              borderTop: `3px solid ${color}`,
            }}
          >
            {/* City name */}
            <h3 className="text-white font-semibold text-base leading-tight">
              {city.city}
            </h3>

            {/* AQI + category badge */}
            <div className="flex items-end gap-3">
              <span
                className="text-5xl font-extrabold leading-none tabular-nums"
                style={{ color }}
              >
                {city.current_aqi}
              </span>
              <span
                className="text-xs px-2 py-1 rounded-full font-semibold mb-0.5"
                style={{ color, backgroundColor: `${color}1a` }}
              >
                {city.category}
              </span>
            </div>

            {/* 24h trend */}
            <div className="flex items-center gap-1.5">
              {isNeutral ? (
                <Minus size={14} className="text-gray-500" aria-hidden />
              ) : isWorse ? (
                <TrendingUp size={14} className="text-red-400" aria-hidden />
              ) : (
                <TrendingDown size={14} className="text-green-400" aria-hidden />
              )}
              <span
                className={`text-sm font-medium ${
                  isNeutral
                    ? 'text-gray-500'
                    : isWorse
                    ? 'text-red-400'
                    : 'text-green-400'
                }`}
              >
                {isNeutral
                  ? 'Unchanged'
                  : `${isWorse ? '+' : '−'}${trendAbs}%`}
              </span>
              <span className="text-xs text-gray-600 ml-0.5">vs 24 h ago</span>
            </div>

            {/* Forecast peak */}
            <div
              className="p-3 rounded-lg mt-auto"
              style={{ backgroundColor: '#0b1120', border: '1px solid #1f2937' }}
            >
              <p className="text-xs text-gray-600 mb-1 uppercase tracking-wide font-medium">
                Forecast Peak
              </p>
              <p
                className="font-bold tabular-nums"
                style={{ color: getAQIColor(city.forecast_peak) }}
              >
                AQI {city.forecast_peak}
              </p>
              <p className="text-xs text-gray-500 mt-0.5">
                {formatPeakAt(city.forecast_peak_at)}
              </p>
            </div>
          </article>
        )
      })}
    </div>
  )
}
