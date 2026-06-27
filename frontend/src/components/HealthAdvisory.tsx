import {
  Wind,
  AlertTriangle,
  HeartPulse,
  CheckCircle,
  ShieldAlert,
} from 'lucide-react'
import type { HealthInfo } from '@/lib/types'

interface Props {
  health: HealthInfo
  category: string
}

const RISK_PALETTE: Record<string, { bg: string; border: string; text: string }> = {
  good:         { bg: '#22c55e18', border: '#22c55e40', text: '#22c55e' },
  low:          { bg: '#22c55e18', border: '#22c55e40', text: '#22c55e' },
  moderate:     { bg: '#eab30818', border: '#eab30840', text: '#eab308' },
  high:         { bg: '#ef444418', border: '#ef444440', text: '#ef4444' },
  'very high':  { bg: '#a855f718', border: '#a855f740', text: '#a855f7' },
  hazardous:    { bg: '#7f1d1d30', border: '#ef444460', text: '#fca5a5' },
}

const DEFAULT_PALETTE = { bg: '#1f293780', border: '#374151', text: '#9ca3af' }

function getPalette(level: string) {
  return RISK_PALETTE[level.toLowerCase()] ?? DEFAULT_PALETTE
}

function RiskIcon({ level }: { level: string }) {
  const lo = level.toLowerCase()
  if (lo === 'good' || lo === 'low') return <CheckCircle size={20} />
  if (lo === 'hazardous') return <ShieldAlert size={20} />
  return <AlertTriangle size={20} />
}

export default function HealthAdvisory({ health, category }: Props) {
  const palette = getPalette(health.risk_level)
  const isElevated = !['good', 'low'].includes(health.risk_level.toLowerCase())

  return (
    <div
      className="rounded-xl p-6 space-y-5"
      style={{ backgroundColor: '#111827', border: '1px solid #1f2937' }}
    >
      {/* ── Header ─────────────────────────────────────────────────────────── */}
      <div className="flex items-center gap-2.5">
        <Wind size={20} className="text-blue-400" aria-hidden />
        <h2 className="text-lg font-semibold text-white">Health Advisory</h2>
      </div>

      {/* ── Risk level card ─────────────────────────────────────────────────── */}
      <div
        className="flex items-center gap-4 p-4 rounded-lg"
        style={{ backgroundColor: palette.bg, border: `1px solid ${palette.border}` }}
      >
        <span style={{ color: palette.text }} aria-hidden>
          <RiskIcon level={health.risk_level} />
        </span>
        <div className="flex-1 min-w-0">
          <p className="text-xs text-gray-500 uppercase tracking-wide font-medium">Risk Level</p>
          <p className="font-bold capitalize mt-0.5" style={{ color: palette.text }}>
            {health.risk_level}
          </p>
        </div>
        <div className="text-right flex-shrink-0">
          <p className="text-xs text-gray-500 uppercase tracking-wide font-medium">Category</p>
          <p className="font-semibold text-white text-sm mt-0.5">{category}</p>
        </div>
      </div>

      {/* ── Sensitive groups warning ────────────────────────────────────────── */}
      {health.sensitive_groups && (
        <div
          className="flex items-start gap-3 p-4 rounded-lg"
          style={{ backgroundColor: '#f9731612', border: '1px solid #f9731635' }}
        >
          <HeartPulse
            size={20}
            className="text-orange-400 flex-shrink-0 mt-0.5"
            aria-hidden
          />
          <div>
            <p className="text-orange-300 font-semibold text-sm">Sensitive Groups Affected</p>
            <p className="text-gray-400 text-sm mt-1 leading-relaxed">
              People with respiratory or cardiovascular conditions, children, the elderly,
              and outdoor workers should take extra precautions.
            </p>
          </div>
        </div>
      )}

      {/* ── Recommendations list ────────────────────────────────────────────── */}
      {health.recommendations.length > 0 && (
        <div>
          <h3 className="flex items-center gap-2 text-sm font-semibold text-gray-300 mb-3">
            <CheckCircle size={15} className="text-green-400" aria-hidden />
            Recommendations
          </h3>
          <ul className="space-y-2.5">
            {health.recommendations.map((rec, i) => (
              <li
                key={i}
                className="flex items-start gap-2.5 text-sm text-gray-300 leading-relaxed"
              >
                <span
                  className="mt-1.5 h-1.5 w-1.5 rounded-full flex-shrink-0"
                  style={{ backgroundColor: '#3b82f6' }}
                  aria-hidden
                />
                {rec}
              </li>
            ))}
          </ul>
        </div>
      )}

      {/* ── No recommendations fallback ─────────────────────────────────────── */}
      {health.recommendations.length === 0 && !isElevated && (
        <div className="flex items-center gap-2.5 text-green-400 text-sm">
          <CheckCircle size={16} aria-hidden />
          Air quality is good. No special precautions needed.
        </div>
      )}
    </div>
  )
}
