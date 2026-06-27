import type { Config } from 'tailwindcss'

const config: Config = {
  content: ['./src/**/*.{ts,tsx}'],
  darkMode: 'class',
  theme: {
    extend: {
      colors: {
        aqi: {
          good: '#22c55e',
          moderate: '#eab308',
          sensitive: '#f97316',
          unhealthy: '#ef4444',
          veryUnhealthy: '#a855f7',
          hazardous: '#7f1d1d',
        },
      },
      animation: {
        'pulse-slow': 'pulse 3s cubic-bezier(0.4, 0, 0.6, 1) infinite',
      },
    },
  },
  plugins: [],
}

export default config
