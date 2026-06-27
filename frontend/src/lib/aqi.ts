/** Returns the hex fill color for a given AQI value. */
export function getAQIColor(aqi: number): string {
  if (aqi <= 50) return '#22c55e'   // Good
  if (aqi <= 100) return '#eab308'  // Moderate
  if (aqi <= 150) return '#f97316'  // Unhealthy for Sensitive Groups
  if (aqi <= 200) return '#ef4444'  // Unhealthy
  if (aqi <= 300) return '#a855f7'  // Very Unhealthy
  return '#7f1d1d'                  // Hazardous
}

/** Returns a human-readable category label for a given AQI value. */
export function getAQICategory(aqi: number): string {
  if (aqi <= 50) return 'Good'
  if (aqi <= 100) return 'Moderate'
  if (aqi <= 150) return 'Unhealthy for Sensitive Groups'
  if (aqi <= 200) return 'Unhealthy'
  if (aqi <= 300) return 'Very Unhealthy'
  return 'Hazardous'
}

/**
 * Returns a text color suitable for rendering AQI values as text.
 * For hazardous (very dark red), lightens to a readable variant.
 */
export function getAQITextColor(aqi: number): string {
  if (aqi > 300) return '#fca5a5' // light red for contrast on dark bg
  return getAQIColor(aqi)
}

/** Maps a pollutant key like 'pm25' to a display string like 'PM2.5'. */
export function formatPollutant(key: string): string {
  const MAP: Record<string, string> = {
    pm25: 'PM2.5',
    pm10: 'PM10',
    o3: 'O₃',
    no2: 'NO₂',
    so2: 'SO₂',
    co: 'CO',
    nh3: 'NH₃',
  }
  return MAP[key] ?? key.toUpperCase()
}

/** Returns a short category label (≤10 chars) suitable for badges and compact UI. */
export function getAQIShortCategory(aqi: number): string {
  if (aqi <= 50) return 'Good'
  if (aqi <= 100) return 'Moderate'
  if (aqi <= 150) return 'Sensitive'
  if (aqi <= 200) return 'Unhealthy'
  if (aqi <= 300) return 'Very Unhealthy'
  return 'Hazardous'
}
