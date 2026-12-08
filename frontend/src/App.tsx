import { useCallback, useRef, useState } from 'react'
import ForecastSlider from './components/ForecastSlider'
import Legend from './components/Legend'
import MapView from './components/MapView'
import RouteList from './components/RouteList'
import TripForm from './components/TripForm'
import { fetchCorridor, fetchPlan } from './lib/api'
import type { Corridor, Plan, Reason, Route, TripInput } from './lib/types'

type Trip = Omit<TripInput, 'interval_mi'>

function reasonText(reason: Reason, route: Route) {
  switch (reason) {
    case 'no_travel':
      return route.summary.passable
        ? 'It is the only option that avoids No Travel conditions.'
        : 'Every option crosses No Travel conditions; this one has the fewest such miles.'
    case 'severe':
      return 'It has the fewest miles in Severe conditions.'
    case 'high':
      return 'It has the fewest miles in High-risk conditions.'
    case 'average_risk':
      return 'It has the lowest average weather risk.'
    case 'travel_time':
      return 'It is the fastest of the routes with the lowest weather risk.'
    case 'tie':
      return 'It ties with the next option on weather risk and travel time.'
    case 'only_route':
      return 'It is the only route found.'
  }
}

export default function App() {
  const [trip, setTrip] = useState<Trip | null>(null)
  const [spacing, setSpacing] = useState<TripInput['interval_mi']>(25)
  const [plan, setPlan] = useState<Plan | null>(null)
  const [corridor, setCorridor] = useState<Corridor | null>(null)
  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [hour, setHour] = useState(0)
  const [showHeatmap, setShowHeatmap] = useState(true)
  const [busy, setBusy] = useState(false)
  const [corridorLoading, setCorridorLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const planRequest = useRef<AbortController | null>(null)
  const corridorRequest = useRef<AbortController | null>(null)

  const loadPlan = useCallback(async (next: Trip, spacing: TripInput['interval_mi']) => {
    planRequest.current?.abort()
    const controller = new AbortController()
    planRequest.current = controller
    setBusy(true)
    setError(null)
    try {
      const result = await fetchPlan({ ...next, interval_mi: spacing }, controller.signal)
      setPlan(result)
      setSelectedId((current) =>
        result.routes.some((r) => r.id === current) ? current : result.recommended_id,
      )
      return true
    } catch (err) {
      if (!controller.signal.aborted) setError((err as Error).message)
      return false
    } finally {
      if (planRequest.current === controller) setBusy(false)
    }
  }, [])

  const loadCorridor = useCallback(async (next: Trip) => {
    corridorRequest.current?.abort()
    const controller = new AbortController()
    corridorRequest.current = controller
    setCorridorLoading(true)
    try {
      setCorridor(await fetchCorridor({ ...next, interval_mi: 25 }, controller.signal))
    } catch {
      if (!controller.signal.aborted) setCorridor(null)
    } finally {
      if (corridorRequest.current === controller) setCorridorLoading(false)
    }
  }, [])

  const submit = async (next: Trip) => {
    setTrip(next)
    setHour(0)
    setCorridor(null)
    setSelectedId(null)
    if (await loadPlan(next, spacing)) loadCorridor(next)
  }

  const changeSpacing = (next: TripInput['interval_mi']) => {
    setSpacing(next)
    if (trip) loadPlan(trip, next)
  }

  const recommended = plan?.routes.find((r) => r.recommended)

  return (
    <div className="layout">
      <aside className="panel">
        <header className="brand">
          <h1>Route Planner</h1>
          <p>Compare truck routes by forecast weather along the way.</p>
        </header>
        <TripForm busy={busy} interval={spacing} onIntervalChange={changeSpacing} onSubmit={submit} />

        {error && <p className="message error">{error}</p>}
        {plan?.notice && <p className="message">{plan.notice}</p>}
        {plan?.provider === 'osrm' && (
          <p className="message subtle">
            This trip is longer than the free truck router allows, so these are car routes from
            OSRM and do not account for truck restrictions.
          </p>
        )}

        {plan && recommended && (
          <p className="summary">
            Take <strong>Route {recommended.id}</strong>. {reasonText(plan.reason, recommended)}
          </p>
        )}
        {plan && <RouteList routes={plan.routes} selectedId={selectedId} onSelect={setSelectedId} />}
        <Legend />
      </aside>

      <main className="map-area">
        <MapView
          plan={plan}
          corridor={corridor}
          selectedId={selectedId}
          hour={hour}
          showHeatmap={showHeatmap}
          onSelect={setSelectedId}
        />
        {plan && (
          <ForecastSlider
            start={corridor?.start ?? plan.departure}
            hours={corridor?.hours ?? 48}
            hour={hour}
            showHeatmap={showHeatmap}
            loading={corridorLoading}
            onHourChange={setHour}
            onToggle={setShowHeatmap}
          />
        )}
      </main>
    </div>
  )
}
