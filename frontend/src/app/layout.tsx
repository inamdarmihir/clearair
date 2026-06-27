import type { Metadata } from 'next'
import './globals.css'
import Navbar from '@/components/Navbar'

export const metadata: Metadata = {
  title: 'ClearAir — AQI Forecast',
  description:
    'AI-powered urban air quality forecasting platform using TimesFM for 72-hour PM2.5, PM10, O₃ and NO₂ predictions.',
}

export default function RootLayout({
  children,
}: {
  children: React.ReactNode
}) {
  return (
    <html lang="en" className="dark">
      <body
        className="min-h-screen antialiased"
        style={{ backgroundColor: '#0b1120', color: '#f9fafb' }}
      >
        <Navbar />
        {children}
      </body>
    </html>
  )
}
