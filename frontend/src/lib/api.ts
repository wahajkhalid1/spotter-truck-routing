import type { Corridor, Plan, TripInput } from './types'

const BASE = import.meta.env.VITE_API_URL ?? ''

export class ApiError extends Error {}

async function post<T>(path: string, body: unknown, signal?: AbortSignal): Promise<T> {
  const response = await fetch(`${BASE}/api/${path}/`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify(body),
    signal,
  })
  const data = await response.json().catch(() => ({}))
  if (!response.ok) throw new ApiError(readError(data))
  return data as T
}

function readError(data: Record<string, unknown>): string {
  if (typeof data.detail === 'string') return data.detail
  const first = Object.values(data)[0]
  if (Array.isArray(first) && typeof first[0] === 'string') return first[0]
  return 'Something went wrong. Try again.'
}

export const fetchPlan = (trip: TripInput, signal?: AbortSignal) => post<Plan>('plan', trip, signal)

export const fetchCorridor = (trip: TripInput, signal?: AbortSignal) =>
  post<Corridor>('corridor', trip, signal)

export async function fetchSuggestions(query: string, signal?: AbortSignal): Promise<string[]> {
  const response = await fetch(`${BASE}/api/suggest/?q=${encodeURIComponent(query)}`, { signal })
  if (!response.ok) return []
  const data = await response.json()
  return data.suggestions ?? []
}
