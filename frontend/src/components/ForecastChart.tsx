'use client'

import {
  ComposedChart,
  Area,
  Line,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
  ReferenceLine,
  ResponsiveContainer,
} from 'recharts'
import { formatPollutant } from '@/lib/aqi'
import type { HistoryPoint, ForecastPoint } from '@/lib/types'

interface Props {
  history: HistoryPoint[]
  forecast: ForecastPoint[]
  pollutant: string
  unit: string
  city: string
}

interface ChartPoint {
  label: string
  hist: number | null
  pred: number | null
  lower: number | null
  /** upper - lower; used as the coloured stack height */
  bandHeight: number | null
}

function fmtLabel(dt: string): string {
  const d = new Date(dt)
  const mo = d.toLocaleString('en-US', { month: 'short' })
  const day = d.getDate()
  const hr = d.getHours().toString().padStart(2, '0')
  return `${mo} ${day} ${hr}:00`
}

// ── Custom tooltip ─────────────────────────────────────────────────────────────

interface TooltipItem {
  dataKey: string
  value: number | null
  name: string
  color: string
}

function ChartTooltip({
  active,
  payload,
  label,
  unit,
}: {
  active?: boolean
  payload?: TooltipItem[]
  label?: string
  unit: string
}) {
  if (!active || !payload?.length) return null

  const hist = payload.find(p => p.dataKey === 'hist')
  const pred = payload.find(p => p.dataKey === 'pred')
  const lower = payload.find(p => p.dataKey === 'lower')
  const band = payload.find(p => p.dataKey === 'bandHeight')

  const lowerVal = lower?.value ?? null
  const upperVal = lowerVal !== null && band?.value != null ? lowerVal + band.value : null

  return (
    <div
      className="rounded-lg p-3 text-sm shadow-2xl"
      style={{
        backgroundColor: '#0f172a',
        border: '1px solid #334155',
        minWidth: 160,
      }}
    >
      <p className="text-slate-400 text-xs font-medium mb-2">{label}</p>
      {hist?.value != null && (
        <p style={{ color: '#3b82f6' }} className="mb-1">
          Historical:{' '}
          <span className="font-semibold">
            {hist.value.toFixed(1)}
          </span>{' '}
          {unit}
        </p>
      )}
      {pred?.value != null && (
        <p style={{ color: '#f97316' }} className="mb-1">
          Forecast:{' '}
          <span className="font-semibold">
            {pred.value.toFixed(1)}
          </span>{' '}
          {unit}
        </p>
      )}
      {lowerVal != null && upperVal != null && (
        <p className="text-slate-500 text-xs mt-1.5">
          95% CI: {lowerVal.toFixed(1)} – {upperVal.toFixed(1)} {unit}
        </p>
      )}
    </div>
  )
}

// ── Component ──────────────────────────────────────────────────────────────────

export default function ForecastChart({
  history,
  forecast,
  pollutant,
  unit,
  city,
}: Props) {
  const label = formatPollutant(pollutant)

  const chartData: ChartPoint[] = [
    ...history.map(p => ({
      label: fmtLabel(p.datetime),
      hist: p.value,
      pred: null,
      lower: null,
      bandHeight: null,
    })),
    ...forecast.map(p => ({
      label: fmtLabel(p.datetime),
      hist: null,
      pred: p.value,
      lower: p.lower,
      bandHeight: p.upper - p.lower,
    })),
  ]

  const boundaryLabel =
    history.length > 0 ? fmtLabel(history[history.length - 1].datetime) : null

  // Show ~6 x-axis labels regardless of point count
  const xInterval = Math.max(Math.floor(chartData.length / 6) - 1, 0)

  return (
    <div
      className="rounded-xl p-5"
      style={{ backgroundColor: '#111827', border: '1px solid #1f2937' }}
    >
      <div className="mb-5">
        <h2 className="text-lg font-semibold text-white">
          {label} Forecast — {city}
        </h2>
        <p className="text-sm text-gray-500 mt-0.5">
          Historical data + 72-hour AI forecast with 95% confidence band
        </p>
      </div>

      <ResponsiveContainer width="100%" height={380}>
        <ComposedChart data={chartData} margin={{ top: 8, right: 16, bottom: 8, left: 8 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#1f2937" vertical={false} />

          <XAxis
            dataKey="label"
            tick={{ fill: '#6b7280', fontSize: 11 }}
            tickLine={false}
            axisLine={{ stroke: '#374151' }}
            interval={xInterval}
          />

          <YAxis
            tick={{ fill: '#6b7280', fontSize: 11 }}
            tickLine={false}
            axisLine={false}
            width={48}
            tickFormatter={v => `${v}`}
            label={{
              value: unit,
              angle: -90,
              position: 'insideLeft',
              offset: 8,
              fill: '#4b5563',
              fontSize: 11,
            }}
          />

          <Tooltip
            content={props => (
              <ChartTooltip
                active={props.active}
                payload={props.payload as TooltipItem[]}
                label={props.label as string}
                unit={unit}
              />
            )}
          />

          <Legend
            wrapperStyle={{ fontSize: 12, color: '#9ca3af', paddingTop: 12 }}
          />

          {/* ── Confidence band (stacked areas) ────────────────────────────── */}
          {/* Area 1: transparent base from 0 → lower; sets the stack floor */}
          <Area
            dataKey="lower"
            stackId="ci"
            fill="transparent"
            stroke="none"
            legendType="none"
            dot={false}
            activeDot={false}
            connectNulls={false}
            isAnimationActive={false}
          />
          {/* Area 2: coloured band from lower → upper */}
          <Area
            dataKey="bandHeight"
            stackId="ci"
            fill="#f97316"
            fillOpacity={0.15}
            stroke="#f97316"
            strokeOpacity={0.25}
            strokeWidth={1}
            name="95% Confidence Band"
            dot={false}
            activeDot={false}
            connectNulls={false}
            isAnimationActive={false}
          />

          {/* ── Historical line ─────────────────────────────────────────────── */}
          <Line
            dataKey="hist"
            name={`${label} (Historical)`}
            stroke="#3b82f6"
            strokeWidth={2}
            dot={false}
            activeDot={{ r: 4, fill: '#3b82f6', strokeWidth: 0 }}
            connectNulls={false}
          />

          {/* ── Forecast line ───────────────────────────────────────────────── */}
          <Line
            dataKey="pred"
            name={`${label} (Forecast)`}
            stroke="#f97316"
            strokeWidth={2}
            strokeDasharray="6 3"
            dot={false}
            activeDot={{ r: 4, fill: '#f97316', strokeWidth: 0 }}
            connectNulls={false}
          />

          {/* ── "Now" reference line ────────────────────────────────────────── */}
          {boundaryLabel && (
            <ReferenceLine
              x={boundaryLabel}
              stroke="#6b7280"
              strokeDasharray="4 4"
              strokeWidth={1}
              label={{
                value: 'Now',
                fill: '#9ca3af',
                fontSize: 11,
                position: 'insideTopRight',
                offset: 4,
              }}
            />
          )}
        </ComposedChart>
      </ResponsiveContainer>
    </div>
  )
}
