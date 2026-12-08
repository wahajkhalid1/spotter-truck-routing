import { useEffect, useId, useState } from 'react'
import { fetchSuggestions } from '../lib/api'

type Props = {
  label: string
  name: string
  value: string
  onChange: (value: string) => void
}

export default function PlaceInput({ label, name, value, onChange }: Props) {
  const listId = useId()
  const [options, setOptions] = useState<string[]>([])
  const [typed, setTyped] = useState(false)

  useEffect(() => {
    if (!typed || value.trim().length < 3) return
    const controller = new AbortController()
    const timer = setTimeout(() => {
      fetchSuggestions(value, controller.signal)
        .then(setOptions)
        .catch(() => {})
    }, 250)
    return () => {
      clearTimeout(timer)
      controller.abort()
    }
  }, [value, typed])

  return (
    <label className="field">
      <span>{label}</span>
      <input
        name={name}
        value={value}
        list={listId}
        autoComplete="off"
        required
        onChange={(event) => {
          setTyped(true)
          onChange(event.target.value)
        }}
      />
      <datalist id={listId}>
        {options.map((option) => (
          <option key={option} value={option} />
        ))}
      </datalist>
    </label>
  )
}
