import { formatDuration, formatMiles, formatShortTime } from '../lib/format'
import { LEVELS, levelLabel } from '../lib/risk'
import type { Route } from '../lib/types'

type Props = {
  routes: Route[]
  selectedId: string | null
  onSelect: (id: string) => void
}

function RiskBar({ route }: { route: Route }) {
  const total = Object.values(route.summary.miles_by_level).reduce((a, b) => a + b, 0) || 1
  return (
    <div className="risk-bar" aria-hidden>
      {LEVELS.map(({ key, color }) => {
        const miles = route.summary.miles_by_level[key]
        return miles > 0 ? (
          <span key={key} style={{ width: `${(miles / total) * 100}%`, background: color }} />
        ) : null
      })}
    </div>
  )
}

function riskLine(route: Route) {
  const m = route.summary.miles_by_level
  const parts = (['no_travel', 'severe', 'high', 'moderate'] as const)
    .filter((key) => m[key] > 0)
    .map((key) => `${formatMiles(m[key])} ${LEVELS.find((l) => l.key === key)!.label}`)
  return parts.length ? parts.join(' · ') : 'Low risk the whole way'
}

export default function RouteList({ routes, selectedId, onSelect }: Props) {
  return (
    <ol className="route-list">
      {routes.map((route) => (
        <li key={route.id}>
          <button
            type="button"
            className={`route-card${route.id === selectedId ? ' selected' : ''}`}
            data-route={route.id}
            onClick={() => onSelect(route.id)}
          >
            <div className="route-head">
              <span className="route-id">Route {route.id}</span>
              {route.recommended && <span className="badge">Recommended</span>}
              <span className={`worst level-${route.summary.worst_level}`}>
                {levelLabel(route.summary.worst_level)}
              </span>
            </div>
            <div className="route-stats">
              <span>{formatDuration(route.duration_s)}</span>
              <span>{formatMiles(route.distance_mi)}</span>
              <span>arrives {formatShortTime(route.arrival)}</span>
            </div>
            <RiskBar route={route} />
            <div className="route-risk">
              {riskLine(route)}
              <span className="avg">avg risk {route.summary.average_risk.toFixed(2)}</span>
            </div>
          </button>
        </li>
      ))}
    </ol>
  )
}
