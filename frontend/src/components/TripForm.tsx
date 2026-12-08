import { type FormEvent, useState } from 'react'
import { fromLocalInput, timeZoneLabel, toLocalInput } from '../lib/format'
import type { TripInput } from '../lib/types'
import PlaceInput from './PlaceInput'

type Props = {
  busy: boolean
  interval: TripInput['interval_mi']
  onIntervalChange: (interval: TripInput['interval_mi']) => void
  onSubmit: (trip: Omit<TripInput, 'interval_mi'>) => void
}

function nextHour() {
  const date = new Date()
  date.setHours(date.getHours() + 1, 0, 0, 0)
  return date
}

export default function TripForm({ busy, interval, onIntervalChange, onSubmit }: Props) {
  const [origin, setOrigin] = useState('Dallas, TX')
  const [destination, setDestination] = useState('Denver, CO')
  const [departure, setDeparture] = useState(() => toLocalInput(nextHour()))
  const [load, setLoad] = useState('42000')
  const [earliest] = useState(() => toLocalInput(new Date()))

  const submit = (event: FormEvent) => {
    event.preventDefault()
    onSubmit({
      origin: origin.trim(),
      destination: destination.trim(),
      departure: fromLocalInput(departure),
      load_lb: Number(load),
    })
  }

  return (
    <form className="trip-form" onSubmit={submit}>
      <PlaceInput label="Origin" name="origin" value={origin} onChange={setOrigin} />
      <PlaceInput
        label="Destination"
        name="destination"
        value={destination}
        onChange={setDestination}
      />
      <div className="field-row">
        <label className="field">
          <span>Departure ({timeZoneLabel()})</span>
          <input
            type="datetime-local"
            name="departure"
            value={departure}
            min={earliest}
            required
            onChange={(event) => setDeparture(event.target.value)}
          />
        </label>
        <label className="field field-load">
          <span>Load (lb)</span>
          <input
            type="number"
            name="load"
            inputMode="numeric"
            min={1}
            max={200000}
            value={load}
            required
            onChange={(event) => setLoad(event.target.value)}
          />
        </label>
      </div>
      <div className="field">
        <span>Weather checks every</span>
        <div className="segmented" role="radiogroup" aria-label="Checkpoint spacing">
          {([10, 25, 50] as const).map((miles) => (
            <button
              key={miles}
              type="button"
              role="radio"
              aria-checked={interval === miles}
              className={interval === miles ? 'active' : ''}
              onClick={() => onIntervalChange(miles)}
            >
              {miles} mi
            </button>
          ))}
        </div>
      </div>
      <button className="primary" type="submit" disabled={busy}>
        {busy ? 'Checking routes…' : 'Find safest route'}
      </button>
    </form>
  )
}
