'use client'

import { useEffect, useRef, useState } from 'react'
import maplibregl from 'maplibre-gl'
import 'maplibre-gl/dist/maplibre-gl.css'
import { useTheme } from 'next-themes'
import { applyGoogleLikeStyle } from '@/lib/flights-map-style'

export type ExplorePin = {
  id: string
  name: string
  lon: number
  lat: number
  label?: string
  tone: 0 | 1 | 2
  origin?: boolean
  sort?: number
}

const TONE = ['#059669', '#a1a1aa', '#e11d48']
const STYLE_LIGHT = 'https://tiles.openfreemap.org/styles/positron'
const STYLE_DARK = 'https://tiles.openfreemap.org/styles/dark'
const MAX_PILLS = 8
const PILL_GAP_PX = 52

function styleFor(theme?: string) {
  // Dark tiles only in dark/dim mode; light (positron) otherwise, including first paint.
  return theme === 'dark' || theme === 'dim' ? STYLE_DARK : STYLE_LIGHT
}

function covered(map: maplibregl.Map, p: ExplorePin, coverTop: number, coverBottom: number) {
  const y = map.project([p.lon, p.lat]).y
  const h = map.getContainer().clientHeight
  if (coverTop > 0 && y < coverTop + 8) return true
  // Markers use anchor=bottom, so the pin sits on the coord and the pill grows upward.
  if (coverBottom > 0 && y > h - coverBottom - 4) return true
  return false
}

function pillIdsFor(map: maplibregl.Map, pins: ExplorePin[], selectedId?: string, hoveredId?: string, coverTop = 0, coverBottom = 0): Set<string> {
  const b = map.getBounds()
  const inView = (p: ExplorePin) => !p.origin && Number.isFinite(p.lon) && Number.isFinite(p.lat) && b.contains([p.lon, p.lat]) && !covered(map, p, coverTop, coverBottom)
  const visible = pins.filter(inView)
  const pool = visible.length ? visible : pins.filter(p => !p.origin && Number.isFinite(p.lon) && Number.isFinite(p.lat) && !covered(map, p, coverTop, coverBottom))
  const sorted = [...pool].sort((a, b) => (a.sort ?? 1e15) - (b.sort ?? 1e15))
  const chosen: ExplorePin[] = []
  const tooClose = (p: ExplorePin, q: ExplorePin) => {
    const a = map.project([p.lon, p.lat])
    const c = map.project([q.lon, q.lat])
    const wOf = (x: ExplorePin) => Math.max(72, (x.label || '').length * 7.4 + 26)
    const dx = Math.abs(a.x - c.x), dy = Math.abs(a.y - c.y)
    // bounding-box test on the real pill size (city line + price), plus a small gutter
    return dx < (wOf(p) + wOf(q)) / 2 + 8 && dy < 44
  }
  for (const p of sorted) {
    if (chosen.length >= MAX_PILLS) break
    if (chosen.some(q => tooClose(p, q))) continue
    chosen.push(p)
  }
  const force = (id?: string) => {
    if (!id) return
    const s = pins.find(p => p.id === id)
    if (s && !s.origin && !covered(map, s, coverTop, coverBottom) && !chosen.some(p => p.id === s.id)) {
      const overlap = chosen.findIndex(q => tooClose(s, q))
      if (overlap >= 0) chosen[overlap] = s
      else {
        if (chosen.length >= MAX_PILLS) chosen.pop()
        chosen.push(s)
      }
    }
  }
  force(selectedId)
  force(hoveredId)
  return new Set(chosen.map(p => p.id))
}

/** OpenFreeMap tiles (no API key). Light positron style in light mode, dark style in dark/dim, live switch. */
export function ExploreMap({ pins, onPick, className, bare, fitPadding, selectedId, hoveredId, coverTop = 0, coverBottom = 0, onViewChange }: {
  pins: ExplorePin[]; onPick: (id: string) => void; className?: string
  bare?: boolean
  fitPadding?: number | { top: number; bottom: number; left: number; right: number }
  selectedId?: string
  hoveredId?: string
  coverTop?: number
  coverBottom?: number
  onViewChange?: (b: { west: number; south: number; east: number; north: number }) => void
}) {
  const { resolvedTheme: nextTheme, forcedTheme } = useTheme()
  // Follow what the page actually renders (class on <html>), which also covers ?theme=dark (forcedTheme).
  const [domTheme, setDomTheme] = useState<string | undefined>(undefined)
  useEffect(() => {
    const read = () => {
      const c = document.documentElement.classList
      setDomTheme(c.contains('dim') ? 'dim' : c.contains('dark') ? 'dark' : 'light')
    }
    read()
    const mo = new MutationObserver(read)
    mo.observe(document.documentElement, { attributes: true, attributeFilter: ['class'] })
    return () => mo.disconnect()
  }, [])
  const resolvedTheme = domTheme ?? forcedTheme ?? nextTheme
  const styleUrl = styleFor(resolvedTheme)
  const themeRef = useRef(resolvedTheme)
  themeRef.current = resolvedTheme
  const ref = useRef<HTMLDivElement>(null)
  const mapRef = useRef<maplibregl.Map | null>(null)
  const markers = useRef<maplibregl.Marker[]>([])
  const styleRef = useRef(styleUrl)
  const onPickRef = useRef(onPick)
  onPickRef.current = onPick
  const pinsRef = useRef(pins)
  pinsRef.current = pins
  const selectedRef = useRef(selectedId)
  selectedRef.current = selectedId
  const hoveredRef = useRef(hoveredId)
  hoveredRef.current = hoveredId
  const coverTopRef = useRef(coverTop)
  coverTopRef.current = coverTop
  const coverBottomRef = useRef(coverBottom)
  coverBottomRef.current = coverBottom
  const onViewChangeRef = useRef(onViewChange)
  onViewChangeRef.current = onViewChange
  const fitPaddingRef = useRef(fitPadding)
  fitPaddingRef.current = fitPadding
  const fittedKey = useRef('')

  const emitView = (map: maplibregl.Map) => {
    const b = map.getBounds()
    onViewChangeRef.current?.({ west: b.getWest(), south: b.getSouth(), east: b.getEast(), north: b.getNorth() })
  }

  const fitToPins = (map: maplibregl.Map) => {
    const bounds = new maplibregl.LngLatBounds()
    let n = 0
    for (const p of pinsRef.current) {
      if (!Number.isFinite(p.lon) || !Number.isFinite(p.lat) || p.origin) continue
      bounds.extend([p.lon, p.lat])
      n++
    }
    const pad = fitPaddingRef.current ?? 48
    const el = map.getContainer()
    if (el.clientWidth < 40 || el.clientHeight < 40) {
      if (!(el as HTMLElement & { _blsFitRo?: boolean })._blsFitRo) {
        ;(el as HTMLElement & { _blsFitRo?: boolean })._blsFitRo = true
        const ro = new ResizeObserver(() => {
          if (el.clientWidth > 40 && el.clientHeight > 40) { ro.disconnect(); (el as HTMLElement & { _blsFitRo?: boolean })._blsFitRo = false; fitToPins(map) }
        })
        ro.observe(el)
      }
      return
    }
    try {
      if (n >= 2) {
        // Near-global pin sets (Anywhere) make fitBounds a no-op or throw in Mercator; use a world camera instead.
        const spanLon = Math.abs(bounds.getEast() - bounds.getWest())
        const spanLat = Math.abs(bounds.getNorth() - bounds.getSouth())
        if (spanLon > 200 || spanLat > 80) map.jumpTo({ center: [15, 18], zoom: 1.45 })
        else map.fitBounds(bounds, { padding: pad, maxZoom: 6, duration: 400 })
      } else if (n === 1) map.jumpTo({ center: bounds.getCenter(), zoom: 4 })
    } catch {
      if (n >= 2) map.jumpTo({ center: [15, 18], zoom: 1.45 })
    }
  }

  const pinKey = (list: ExplorePin[]) => list.filter(p => !p.origin && Number.isFinite(p.lon) && Number.isFinite(p.lat)).map(p => `${p.id}:${p.lon}:${p.lat}`).sort().join('|')

  const draw = (map: maplibregl.Map) => {
    const list = pinsRef.current
    const selected = selectedRef.current
    const hovered = hoveredRef.current
    let pills = new Set<string>()
    try { pills = pillIdsFor(map, list, selected, hovered, coverTopRef.current, coverBottomRef.current) } catch { /* map not ready */ }
    markers.current.forEach(m => m.remove())
    markers.current = []
    for (const p of list) {
      if (!Number.isFinite(p.lon) || !Number.isFinite(p.lat)) continue
      if (!p.origin && covered(map, p, coverTopRef.current, coverBottomRef.current)) continue
      const el = document.createElement('button')
      el.type = 'button'
      el.className = 'flights-pin'
      el.dataset.pin = p.id
      if (p.origin) {
        el.setAttribute('aria-label', p.name)
        el.style.cssText = 'border:0;width:12px;height:12px;border-radius:999px;padding:0;background:#f472b6;box-shadow:0 0 0 2px #fff,0 1px 4px rgba(0,0,0,.35);cursor:default'
      } else {
        const sel = !!(selected && p.id === selected)
        const hov = !!(hovered && p.id === hovered)
        const ring = sel ? '#f59e0b' : hov ? '#f8fafc' : TONE[p.tone]
        const pill = pills.has(p.id) && !!p.label
        if (pill) {
          el.dataset.kind = 'pill'
          el.innerHTML = `<span style="display:block;font:600 9px/1.1 system-ui;opacity:.85;max-width:7.5rem;overflow:hidden;text-overflow:ellipsis">${p.name}</span><span style="display:block;font:700 11px/1.15 system-ui">${p.label}</span>`
          el.style.cssText = `border:0;border-radius:12px;padding:4px 8px;text-align:left;background:#18181b;color:#fff;box-shadow:0 0 0 ${sel || hov ? 3 : 2}px ${ring},0 2px 6px rgba(0,0,0,.35);cursor:pointer;white-space:nowrap;z-index:${sel || hov ? 5 : 2}`
        } else {
          el.dataset.kind = 'dot'
          el.setAttribute('aria-label', `${p.name}${p.label ? ' ' + p.label : ''}`)
          el.style.cssText = `border:0;width:${sel || hov ? 14 : 10}px;height:${sel || hov ? 14 : 10}px;border-radius:999px;padding:0;background:${sel ? '#f59e0b' : TONE[p.tone]};box-shadow:0 0 0 ${sel || hov ? 2 : 0}px ${hov && !sel ? '#f8fafc' : '#fff'},0 1px 4px rgba(0,0,0,.35);cursor:pointer;z-index:${sel || hov ? 5 : 1}`
        }
        el.addEventListener('click', ev => { ev.stopPropagation(); onPickRef.current(p.id) })
      }
      markers.current.push(new maplibregl.Marker({ element: el, anchor: 'bottom' }).setLngLat([p.lon, p.lat]).addTo(map))
    }
  }

  useEffect(() => {
    if (!ref.current || mapRef.current) return
    const map = new maplibregl.Map({
      container: ref.current,
      style: styleUrl,
      attributionControl: { compact: true },
      center: [10, 50],
      zoom: 3,
      dragRotate: false,
      touchPitch: false,
      pitchWithRotate: false,
    })
    map.touchZoomRotate.disableRotation()
    map.addControl(new maplibregl.NavigationControl({ showCompass: false }), 'top-right')
    mapRef.current = map
    styleRef.current = styleUrl
    ;(map.getContainer() as unknown as { _blsMap?: maplibregl.Map })._blsMap = map
    const onView = () => { draw(map); emitView(map) }
    map.on('load', () => {
      applyGoogleLikeStyle(map, themeRef.current)
      // fitBounds before style load is a no-op; apply the current pin set now
      const key = pinKey(pinsRef.current)
      if (key) {
        fittedKey.current = key
        const run = () => fitToPins(map)
        run()
        const el = map.getContainer()
        if (el.clientWidth < 40 || el.clientHeight < 40) {
          const ro = new ResizeObserver(() => {
            if (el.clientWidth > 40 && el.clientHeight > 40) { ro.disconnect(); run() }
          })
          ro.observe(el)
        }
      }
      onView()
    })
    map.on('moveend', onView)
    map.on('zoomend', onView)
    return () => {
      map.off('load', onView)
      map.off('moveend', onView)
      map.off('zoomend', onView)
      delete (map.getContainer() as unknown as { _blsMap?: maplibregl.Map })._blsMap
      map.remove()
      mapRef.current = null
    }
  }, [])

  useEffect(() => {
    const map = mapRef.current
    if (!map) return
    if (styleRef.current !== styleUrl) {
      styleRef.current = styleUrl
      map.setStyle(styleUrl)
      map.once('style.load', () => applyGoogleLikeStyle(map, themeRef.current))
    } else {
      applyGoogleLikeStyle(map, themeRef.current)
    }
  }, [styleUrl, resolvedTheme])

  useEffect(() => {
    const map = mapRef.current
    if (!map) return
    draw(map)
    const key = pinKey(pins)
    if (fittedKey.current !== key) {
      fittedKey.current = key
      // map.loaded() can stay false even after tiles and markers are on screen (style still settling)
      fitToPins(map)
      const k = key
      window.setTimeout(() => { if (fittedKey.current === k) fitToPins(map) }, 250)
      window.setTimeout(() => { if (fittedKey.current === k) fitToPins(map) }, 800)
    }
  }, [pins, fitPadding, selectedId, hoveredId, coverTop, coverBottom])

  return (
    <div className={className || 'h-full w-full'}>
      <div ref={ref} className={bare ? 'h-full w-full' : 'h-full w-full rounded-2xl overflow-hidden border'} data-bl="explore-map" />
      <p className="sr-only">© OpenFreeMap © OpenMapTiles © OpenStreetMap contributors</p>
    </div>
  )
}
