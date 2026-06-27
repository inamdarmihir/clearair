'use client'

import { getAQIColor, formatPollutant } from '@/lib/aqi'
import type { PollutantData } from '@/lib/types'

interface Props {
  pollutants: Record<string, PollutantData>
  selected: string
  onSelect: (p: string) => void
}

const ORDER = ['pm25', 'pm10', 'o3', 'no2']

export default function PollutantTabs({ pollutants, selected, onSelect }: Props) {
  const keys = ORDER.filter(k => k in pollutants)

  return (
    <div className="flex gap-2 flex-wrap" role="tablist" aria-label="Select pollutant">
      {keys.map(key => {
        const data = pollutants[key]
        const isActive = selected === key
        const color = getAQIColor(data.aqi)

        return (
          <button
            key={key}
            role="tab"
            aria-selected={isActive}
            onClick={() => onSelect(key)}
            className={`
              flex items-center gap-2 px-4 py-2.5 rounded-lg text-sm font-medium
              transition-all duration-150 border
            `}
            style={
              isActive
                ? {
                    backgroundColor: color,
                    borderColor: color,
                    color: '#000',
                  }
                : {
                    backgroundColor: '#111827',
                    borderColor: '#374151',
                    color: '#d1d5db',
                  }
            }
          >
            {/* Pollutant name */}
            <span className="font-semibold">{formatPollutant(key)}</span>

            {/* Current value */}
            <span
              className="text-xs"
              style={{ color: isActive ? 'rgba(0,0,0,0.65)' : '#9ca3af' }}
            >
              {data.value.toFixed(1)} {data.unit}
            </span>

            {/* AQI badge */}
            <span
              className="text-xs px-1.5 py-0.5 rounded-full font-bold tabular-nums"
              style={
                isActive
                  ? { backgroundColor: 'rgba(0,0,0,0.18)', color: '#000' }
                  : { backgroundColor: `${color}22`, color }
              }
            >
              {data.aqi}
            </span>
          </button>
        )
      })}
    </div>
  )
}
