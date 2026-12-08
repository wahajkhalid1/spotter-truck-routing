import type { FeatureCollection } from 'geojson'
import {
  type GeoJSONSource,
  LngLatBounds,
  Map as MapLibre,
  type MapLayerMouseEvent,
  Marker,
  NavigationControl,
  Popup,
  setWorkerUrl,
} from 'maplibre-gl'
import workerUrl from 'maplibre-gl/dist/maplibre-gl-worker.mjs?worker&url'
import 'maplibre-gl/dist/maplibre-gl.css'
import { useEffect, useRef, useState } from 'react'
import { formatTime } from '../lib/format'
import { positionAt, riskSegments } from '../lib/geo'
import { LEVELS, levelLabel } from '../lib/risk'
import type { Checkpoint, Corridor, Plan } from '../lib/types'

type Props = {
  plan: Plan | null
  corridor: Corridor | null
  selectedId: string | null
  hour: number
  showHeatmap: boolean
  onSelect: (id: string) => void
}

const STYLE = 'https://tiles.openfreemap.org/styles/positron'
setWorkerUrl(workerUrl)

const HOVER_PX = 8
const EMPTY: FeatureCollection = { type: 'FeatureCollection', features: [] }
const levelColors = ['match', ['get', 'level'], ...LEVELS.flatMap((l, i) => [i, l.color]), '#888']

const heatColor = (hour: number) => [
  'step',
  ['get', `h${hour}`],
  LEVELS[0].color,
  ...LEVELS.slice(1).flatMap((level, i) => [i + 1, level.color]),
]

const selected = ['get', 'selected']

const heatOpacity = (hour: number) => [
  'interpolate',
  ['linear'],
  ['get', `h${hour}`],
  0.8, 0,
  1.2, 0.3,
  2, 0.45,
  4, 0.6,
]

function popupHtml(cp: Checkpoint, routeId: string) {
  const rows = [
    ['Wind', `${cp.wind_mph} mph (gusts ${cp.gust_mph})`],
    ['Rain', `${cp.rain_in_hr} in/hr`],
    ['Snow', `${cp.snow_in_hr} in/hr`],
  ]
  const cause = cp.drivers.length ? ` · ${cp.drivers.join(', ')}` : ''
  return `
    <div class="cp-popup">
      <strong class="level-${cp.level}">${levelLabel(cp.level)}${cause}</strong>
      <div class="cp-meta">Route ${routeId} · mile ${Math.round(cp.mile)} · arrives ${formatTime(cp.eta)}</div>
      <table>${rows.map(([k, v]) => `<tr><th>${k}</th><td>${v}</td></tr>`).join('')}</table>
    </div>`
}

export default function MapView({ plan, corridor, selectedId, hour, showHeatmap, onSelect }: Props) {
  const container = useRef<HTMLDivElement>(null)
  const map = useRef<MapLibre | null>(null)
  const markers = useRef<Marker[]>([])
  const onSelectRef = useRef(onSelect)
  const [ready, setReady] = useState(false)

  useEffect(() => {
    onSelectRef.current = onSelect
  }, [onSelect])

  useEffect(() => {
    const instance = new MapLibre({
      container: container.current!,
      style: STYLE,
      center: [-98.5, 39.5],
      zoom: 3.6,
      attributionControl: { compact: true },
    })
    map.current = instance
    instance.addControl(new NavigationControl({ showCompass: false }), 'top-right')

    instance.on('load', () => {
      instance.addSource('heat', { type: 'geojson', data: EMPTY })
      instance.addSource('routes', { type: 'geojson', data: EMPTY })
      instance.addSource('risk', { type: 'geojson', data: EMPTY })
      instance.addSource('checkpoints', { type: 'geojson', data: EMPTY })
      instance.addSource('truck', { type: 'geojson', data: EMPTY })

      instance.addLayer({
        id: 'heat',
        type: 'circle',
        source: 'heat',
        paint: {
          'circle-radius': ['interpolate', ['exponential', 2], ['zoom'], 0, 0.8, 12, 3277],
          'circle-blur': 1,
          'circle-color': heatColor(0) as never,
          'circle-opacity': heatOpacity(0) as never,
        },
      })
      instance.addLayer({
        id: 'routes-casing',
        type: 'line',
        source: 'routes',
        layout: { 'line-join': 'round', 'line-cap': 'round' },
        paint: { 'line-color': '#ffffff', 'line-width': 7, 'line-opacity': 0.9 },
      })
      instance.addLayer({
        id: 'routes',
        type: 'line',
        source: 'routes',
        layout: { 'line-join': 'round', 'line-cap': 'round' },
        paint: { 'line-color': '#8a97a3', 'line-width': 4 },
      })
      instance.addLayer({
        id: 'routes-hit',
        type: 'line',
        source: 'routes',
        paint: { 'line-color': '#000000', 'line-width': 18, 'line-opacity': 0 },
      })
      instance.addLayer({
        id: 'risk',
        type: 'line',
        source: 'risk',
        layout: {
          'line-join': 'round',
          'line-cap': 'round',
          'line-sort-key': ['case', selected, 1, 0] as never,
        },
        paint: {
          'line-color': levelColors as never,
          'line-width': ['case', selected, 5.5, 3.5] as never,
          'line-opacity': ['case', selected, 1, 0.55] as never,
        },
      })
      instance.addLayer({
        id: 'checkpoints',
        type: 'circle',
        source: 'checkpoints',
        layout: { 'circle-sort-key': ['case', selected, 1, 0] as never },
        paint: {
          'circle-radius': [
            'interpolate',
            ['linear'],
            ['zoom'],
            3,
            ['case', selected, 1.6, 1],
            5,
            ['case', selected, 2.6, 1.6],
            8,
            ['case', selected, 6, 3.5],
          ] as never,
          'circle-color': levelColors as never,
          'circle-opacity': ['case', selected, 1, 0.6] as never,
          'circle-stroke-color': '#ffffff',
          'circle-stroke-width': ['interpolate', ['linear'], ['zoom'], 4, 0.4, 7, 1.5],
        },
      })
      instance.addLayer({
        id: 'truck',
        type: 'circle',
        source: 'truck',
        paint: {
          'circle-radius': 7,
          'circle-color': '#0b3d4f',
          'circle-stroke-color': '#ffffff',
          'circle-stroke-width': 3,
        },
      })

      const popup = new Popup({ closeButton: false, offset: 10, maxWidth: '260px' })
      instance.on('mousemove', (event) => {
        const { x, y } = event.point
        const feature = instance.queryRenderedFeatures(
          [
            [x - HOVER_PX, y - HOVER_PX],
            [x + HOVER_PX, y + HOVER_PX],
          ],
          { layers: ['checkpoints'] },
        )[0]
        if (!feature) {
          popup.remove()
          return
        }
        const cp = JSON.parse(feature.properties.data) as Checkpoint
        popup
          .setLngLat([cp.lng, cp.lat])
          .setHTML(popupHtml(cp, feature.properties.route))
          .addTo(instance)
      })
      instance.on('mouseenter', 'routes-hit', () => (instance.getCanvas().style.cursor = 'pointer'))
      instance.on('mouseleave', 'routes-hit', () => (instance.getCanvas().style.cursor = ''))
      instance.on('click', 'routes-hit', (event: MapLayerMouseEvent) => {
        const id = event.features?.[0]?.properties.id
        if (id) onSelectRef.current(id)
      })

      setReady(true)
    })

    return () => instance.remove()
  }, [])

  useEffect(() => {
    const instance = map.current
    if (!ready || !instance) return
    markers.current.forEach((marker) => marker.remove())
    markers.current = []

    const routes = plan?.routes ?? []
    ;(instance.getSource('routes') as GeoJSONSource).setData({
      type: 'FeatureCollection',
      features: routes.map((route) => ({
        type: 'Feature',
        properties: { id: route.id },
        geometry: { type: 'LineString', coordinates: route.geometry },
      })),
    })

    if (!plan || !routes.length) return
    for (const [place, kind] of [
      [plan.origin, 'origin'],
      [plan.destination, 'destination'],
    ] as const) {
      const el = document.createElement('div')
      el.className = `pin pin-${kind}`
      markers.current.push(
        new Marker({ element: el }).setLngLat([place.lng, place.lat]).addTo(instance),
      )
    }

    const bounds = new LngLatBounds()
    routes.forEach((route) => route.geometry.forEach((point) => bounds.extend(point)))
    instance.fitBounds(bounds, { padding: { top: 60, bottom: 140, left: 60, right: 60 }, duration: 700 })
  }, [plan, ready])

  useEffect(() => {
    const instance = map.current
    if (!ready || !instance) return
    const routes = plan?.routes ?? []

    ;(instance.getSource('risk') as GeoJSONSource).setData({
      type: 'FeatureCollection',
      features: routes.flatMap((route) =>
        riskSegments(route).map((segment) => ({
          type: 'Feature' as const,
          properties: { level: segment.level, selected: route.id === selectedId },
          geometry: { type: 'LineString' as const, coordinates: segment.coordinates },
        })),
      ),
    })
    ;(instance.getSource('checkpoints') as GeoJSONSource).setData({
      type: 'FeatureCollection',
      features: routes.flatMap((route) =>
        route.checkpoints.map((cp) => ({
          type: 'Feature' as const,
          properties: {
            level: cp.level,
            route: route.id,
            selected: route.id === selectedId,
            data: JSON.stringify(cp),
          },
          geometry: { type: 'Point' as const, coordinates: [cp.lng, cp.lat] },
        })),
      ),
    })
  }, [plan, selectedId, ready])

  useEffect(() => {
    const instance = map.current
    if (!ready || !instance) return
    ;(instance.getSource('heat') as GeoJSONSource).setData(
      corridor
        ? {
            type: 'FeatureCollection',
            features: corridor.points.map((point, i) => ({
              type: 'Feature',
              properties: Object.fromEntries(corridor.frames.map((frame, h) => [`h${h}`, frame[i]])),
              geometry: { type: 'Point', coordinates: point },
            })),
          }
        : EMPTY,
    )
  }, [corridor, ready])

  useEffect(() => {
    const instance = map.current
    if (!ready || !instance) return
    instance.setPaintProperty('heat', 'circle-color', heatColor(hour) as never)
    instance.setPaintProperty('heat', 'circle-opacity', heatOpacity(hour) as never)
    instance.setLayoutProperty('heat', 'visibility', showHeatmap ? 'visible' : 'none')

    const route = plan?.routes.find((r) => r.id === selectedId)
    const start = corridor ? Date.parse(corridor.start) : plan ? Date.parse(plan.departure) : 0
    const position = route ? positionAt(route, start + hour * 3_600_000) : null
    ;(instance.getSource('truck') as GeoJSONSource).setData(
      position ? { type: 'Point', coordinates: position } : EMPTY,
    )
  }, [hour, showHeatmap, corridor, plan, selectedId, ready])

  return <div ref={container} className="map" />
}
