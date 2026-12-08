import type { LevelKey } from './types'

export const LEVELS: { key: LevelKey; label: string; color: string }[] = [
  { key: 'low', label: 'Low', color: '#3f9a5b' },
  { key: 'moderate', label: 'Moderate', color: '#d9a400' },
  { key: 'high', label: 'High', color: '#e8762b' },
  { key: 'severe', label: 'Severe', color: '#cf3b2b' },
  { key: 'no_travel', label: 'No Travel', color: '#6d2077' },
]

export const levelColor = (level: number) => LEVELS[level]?.color ?? LEVELS[0].color
export const levelLabel = (level: number) => LEVELS[level]?.label ?? 'Low'
