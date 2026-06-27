'use client'

import { getAQIColor } from '@/lib/aqi'

interface Props {
  aqi: number
  category: string
  /** Rendered pixel size of the gauge. Default 160. */
  size?: number
}

// Gauge geometry constants (based on viewBox 200×200, center 100,100)
const CX = 100
const CY = 100
const R = 80
const STROKE_W = 16
const CIRCUMFERENCE = 2 * Math.PI * R          // ≈ 502.655
const ARC_DEG = 270
const ARC_FRACTION = ARC_DEG / 360             // 0.75
const ARC_LENGTH = CIRCUMFERENCE * ARC_FRACTION // ≈ 376.991
// The SVG circle stroke starts at 3-o'clock; rotating the SVG by 135° moves
// the arc's start to the 7:30 position (bottom-left) so the gap sits at the
// bottom-centre — giving us the familiar semi-open gauge look.
const SVG_ROTATION = 135

export default function AQIGauge({ aqi, category, size = 160 }: Props) {
  const clamped = Math.min(Math.max(aqi, 0), 300)
  const filled = (clamped / 300) * ARC_LENGTH
  // dashoffset > 0 → shifts the pattern forward, revealing less of the stroke
  const dashOffset = ARC_LENGTH - filled
  const color = getAQIColor(aqi)

  const dashArray = `${ARC_LENGTH.toFixed(3)} ${CIRCUMFERENCE.toFixed(3)}`

  return (
    <div
      className="relative flex-shrink-0 select-none"
      style={{ width: size, height: size }}
      aria-label={`AQI ${aqi} — ${category}`}
      role="img"
    >
      <svg
        viewBox="0 0 200 200"
        width={size}
        height={size}
        style={{ transform: `rotate(${SVG_ROTATION}deg)`, display: 'block' }}
        aria-hidden
      >
        {/* Background track */}
        <circle
          cx={CX}
          cy={CY}
          r={R}
          fill="none"
          stroke="#1f2937"
          strokeWidth={STROKE_W}
          strokeDasharray={dashArray}
          strokeLinecap="round"
        />
        {/* Value arc */}
        <circle
          cx={CX}
          cy={CY}
          r={R}
          fill="none"
          stroke={color}
          strokeWidth={STROKE_W}
          strokeDasharray={dashArray}
          strokeDashoffset={dashOffset.toFixed(3)}
          strokeLinecap="round"
          style={{
            transition: 'stroke-dashoffset 0.65s ease-in-out, stroke 0.4s ease',
          }}
        />
      </svg>

      {/* Centre text — overlaid on the SVG via absolute positioning so we
          don't need to counter-rotate SVG text elements. */}
      <div
        className="absolute inset-0 flex flex-col items-center justify-center pointer-events-none"
        style={{ paddingBottom: Math.round(size * 0.1) }}
      >
        <span
          className="font-extrabold leading-none tabular-nums"
          style={{ color, fontSize: Math.round(size * 0.21) }}
        >
          {aqi}
        </span>
        <span
          className="text-gray-400 text-center leading-snug px-3 mt-1"
          style={{ fontSize: Math.round(size * 0.076), maxWidth: size * 0.7 }}
        >
          {category}
        </span>
      </div>
    </div>
  )
}
