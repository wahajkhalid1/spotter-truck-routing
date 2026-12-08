import type { Checkpoint, Route } from './types'

const EARTH_RADIUS_MI = 3958.8

export function haversine([lng1, lat1]: number[], [lng2, lat2]: number[]) {
  const rad = Math.PI / 180
  const dLat = (lat2 - lat1) * rad
  const dLng = (lng2 - lng1) * rad
  const a =
    Math.sin(dLat / 2) ** 2 + Math.cos(lat1 * rad) * Math.cos(lat2 * rad) * Math.sin(dLng / 2) ** 2
  return 2 * EARTH_RADIUS_MI * Math.asin(Math.sqrt(a))
}

function levelAtMile(checkpoints: Checkpoint[], mile: number) {
  let index = 0
  while (
    index < checkpoints.length - 1 &&
    mile > (checkpoints[index].mile + checkpoints[index + 1].mile) / 2
  ) {
    index++
  }
  return checkpoints[index].level
}

export function riskSegments(route: Route) {
  const segments: { level: number; coordinates: [number, number][] }[] = []
  let mile = 0
  route.geometry.forEach((point, i) => {
    if (i > 0) mile += haversine(route.geometry[i - 1], point)
    const level = levelAtMile(route.checkpoints, mile)
    const current = segments[segments.length - 1]
    if (current && current.level === level) {
      current.coordinates.push(point)
    } else {
      segments.push({ level, coordinates: current ? [current.coordinates.at(-1)!, point] : [point] })
    }
  })
  return segments.filter((segment) => segment.coordinates.length > 1)
}

function pointAtMile(geometry: [number, number][], mile: number): [number, number] {
  let travelled = 0
  for (let i = 1; i < geometry.length; i++) {
    const step = haversine(geometry[i - 1], geometry[i])
    if (travelled + step >= mile) {
      const t = step ? (mile - travelled) / step : 0
      return [
        geometry[i - 1][0] + (geometry[i][0] - geometry[i - 1][0]) * t,
        geometry[i - 1][1] + (geometry[i][1] - geometry[i - 1][1]) * t,
      ]
    }
    travelled += step
  }
  return geometry[geometry.length - 1]
}

export function positionAt(route: Route, time: number): [number, number] | null {
  const points = route.checkpoints
  const times = points.map((cp) => Date.parse(cp.eta))
  if (time < times[0] || time > times[times.length - 1]) return null
  for (let i = 1; i < points.length; i++) {
    if (time <= times[i]) {
      const t = (time - times[i - 1]) / (times[i] - times[i - 1] || 1)
      const mile = points[i - 1].mile + (points[i].mile - points[i - 1].mile) * t
      return pointAtMile(route.geometry, mile)
    }
  }
  return null
}
