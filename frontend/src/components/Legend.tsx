import { LEVELS } from '../lib/risk'

export default function Legend() {
  return (
    <ul className="legend">
      {LEVELS.map(({ key, label, color }) => (
        <li key={key}>
          <span style={{ background: color }} />
          {label}
        </li>
      ))}
    </ul>
  )
}
