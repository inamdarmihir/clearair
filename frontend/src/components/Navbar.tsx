import { Wind } from 'lucide-react'

export default function Navbar() {
  return (
    <nav
      className="fixed top-0 left-0 right-0 z-50 flex items-center px-6 h-16"
      style={{
        backgroundColor: '#0f172a',
        borderBottom: '1px solid #1e293b',
        backdropFilter: 'blur(12px)',
        WebkitBackdropFilter: 'blur(12px)',
      }}
    >
      {/* Logo */}
      <div className="flex items-center gap-2 flex-shrink-0">
        <span className="text-xl" aria-hidden>🌬️</span>
        <span className="text-xl font-bold tracking-tight text-white">ClearAir</span>
      </div>

      {/* Tagline — hidden on narrow screens */}
      <span className="ml-4 text-sm text-slate-500 hidden sm:block">
        AI-Powered Air Quality Forecasting
      </span>

      <div className="flex-1" />

      {/* "Powered by TimesFM" badge */}
      <div
        className="flex items-center gap-1.5 text-xs font-medium px-3 py-1.5 rounded-full flex-shrink-0"
        style={{
          backgroundColor: '#0c2340',
          color: '#60a5fa',
          border: '1px solid rgba(37,99,235,0.35)',
        }}
      >
        <Wind size={12} aria-hidden />
        Powered by TimesFM
      </div>
    </nav>
  )
}
