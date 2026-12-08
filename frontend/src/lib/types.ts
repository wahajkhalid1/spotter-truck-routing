export type Place = { label: string; lat: number; lng: number }

export type Checkpoint = {
  mile: number
  lat: number
  lng: number
  eta: string
  level: number
  label: string
  drivers: string[]
  wind_mph: number
  gust_mph: number
  rain_in_hr: number
  snow_in_hr: number
}

export type RouteSummary = {
  miles_by_level: Record<LevelKey, number>
  average_risk: number
  worst_level: number
  passable: boolean
}

export type Route = {
  id: string
  rank: number
  recommended: boolean
  distance_mi: number
  duration_s: number
  arrival: string
  geometry: [number, number][]
  checkpoints: Checkpoint[]
  summary: RouteSummary
}

export type Plan = {
  provider: string
  origin: Place
  destination: Place
  departure: string
  load_lb: number
  interval_mi: number
  routes: Route[]
  recommended_id: string | null
  reason: Reason
  notice: string | null
}

export type Corridor = {
  start: string
  hours: number
  points: [number, number][]
  frames: number[][]
}

export type TripInput = {
  origin: string
  destination: string
  departure: string
  load_lb: number
  interval_mi: 10 | 25 | 50
}

export type LevelKey = 'low' | 'moderate' | 'high' | 'severe' | 'no_travel'

export type Reason =
  | 'no_travel'
  | 'severe'
  | 'high'
  | 'average_risk'
  | 'travel_time'
  | 'tie'
  | 'only_route'
