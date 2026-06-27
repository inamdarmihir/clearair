import type {
  CitiesResponse,
  CurrentAQIResponse,
  ForecastResponse,
  ComparisonResponse,
} from './types'

const BASE =
  process.env.NEXT_PUBLIC_API_URL?.replace(/\/$/, '') ?? 'http://localhost:8000'

async function apiFetch<T>(path: string): Promise<T> {
  const res = await fetch(`${BASE}${path}`, {
    headers: { Accept: 'application/json' },
    // Next.js: opt out of full-route cache so fresh data is fetched each time
    cache: 'no-store',
  })
  if (!res.ok) {
    throw new Error(`API ${path} → ${res.status} ${res.statusText}`)
  }
  return res.json() as Promise<T>
}

export const getCities = (): Promise<CitiesResponse> =>
  apiFetch('/api/cities')

export const getCurrentAQI = (cityId: string): Promise<CurrentAQIResponse> =>
  apiFetch(`/api/current/${encodeURIComponent(cityId)}`)

export const getForecast = (
  cityId: string,
  pollutant: string,
  hours = 72,
): Promise<ForecastResponse> =>
  apiFetch(
    `/api/forecast/${encodeURIComponent(cityId)}?pollutant=${encodeURIComponent(pollutant)}&hours=${hours}`,
  )

export const getComparison = (
  cityIds: string[],
  pollutant: string,
): Promise<ComparisonResponse> =>
  apiFetch(
    `/api/compare?cities=${cityIds.map(encodeURIComponent).join(',')}&pollutant=${encodeURIComponent(pollutant)}`,
  )
