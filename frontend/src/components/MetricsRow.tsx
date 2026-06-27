interface Props {
  mae?: number
  rmse?: number
  smape?: number
}

const METRICS = [
  {
    key: 'mae' as const,
    label: 'MAE',
    description: 'Mean Absolute Error',
    unit: 'µg/m³',
    color: '#3b82f6',
  },
  {
    key: 'rmse' as const,
    label: 'RMSE',
    description: 'Root Mean Square Error',
    unit: 'µg/m³',
    color: '#8b5cf6',
  },
  {
    key: 'smape' as const,
    label: 'sMAPE',
    description: 'Symmetric Mean Abs % Error',
    unit: '%',
    color: '#06b6d4',
  },
]

function Skeleton() {
  return (
    <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
      {[0, 1, 2].map(i => (
        <div
          key={i}
          className="h-[84px] rounded-lg animate-pulse"
          style={{ backgroundColor: '#1f2937' }}
        />
      ))}
    </div>
  )
}

export default function MetricsRow({ mae, rmse, smape }: Props) {
  if (mae === undefined || rmse === undefined || smape === undefined) {
    return <Skeleton />
  }

  const values: Record<string, number> = { mae, rmse, smape }

  return (
    <div>
      <h3 className="text-sm font-semibold text-gray-500 mb-3 uppercase tracking-wide">
        Model Performance
      </h3>
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-4">
        {METRICS.map(m => (
          <div
            key={m.key}
            className="rounded-lg p-4"
            style={{ backgroundColor: '#111827', border: '1px solid #1f2937' }}
          >
            <div className="flex items-baseline gap-1 mb-1">
              <span
                className="text-2xl font-bold tabular-nums"
                style={{ color: m.color }}
              >
                {values[m.key].toFixed(2)}
              </span>
              <span className="text-xs text-gray-600">{m.unit}</span>
            </div>
            <p className="text-sm font-semibold text-white">{m.label}</p>
            <p className="text-xs text-gray-600 mt-0.5">{m.description}</p>
          </div>
        ))}
      </div>
    </div>
  )
}
