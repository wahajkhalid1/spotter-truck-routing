import { formatTime } from '../lib/format'

type Props = {
  start: string
  hours: number
  hour: number
  showHeatmap: boolean
  loading: boolean
  onHourChange: (hour: number) => void
  onToggle: (show: boolean) => void
}

export default function ForecastSlider({
  start,
  hours,
  hour,
  showHeatmap,
  loading,
  onHourChange,
  onToggle,
}: Props) {
  const at = new Date(Date.parse(start) + hour * 3_600_000).toISOString()
  return (
    <div className="forecast">
      <div className="forecast-head">
        <label className="toggle">
          <input
            type="checkbox"
            checked={showHeatmap}
            onChange={(event) => onToggle(event.target.checked)}
          />
          Weather risk heatmap
        </label>
        <span className="forecast-time">
          {loading ? 'Loading forecast…' : `${formatTime(at)} · +${hour} h`}
        </span>
      </div>
      <input
        type="range"
        aria-label="Forecast hour"
        min={0}
        max={hours}
        step={1}
        value={hour}
        disabled={loading}
        onChange={(event) => onHourChange(Number(event.target.value))}
      />
      <div className="forecast-scale">
        <span>Departure</span>
        <span>+24 h</span>
        <span>+48 h</span>
      </div>
    </div>
  )
}
