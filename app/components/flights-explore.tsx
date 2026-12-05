'use client'

import { useEffect, useMemo, useRef, useState, type ReactNode, type PointerEvent as PE } from 'react'
import { createPortal } from 'react-dom'
import dynamic from 'next/dynamic'
import { regionOfCountry, REGIONS, type ExploreItem, type ExploreResponse, type RegionId } from '@/lib/flights'
import { convertFiat, fiatToSats } from '@/lib/money'
import type { FKey } from '@/lib/flights-i18n'
import type { ExplorePin } from '@/components/flights-explore-map'
import { useI18n } from '@/components/i18n-provider'

const ExploreMap = dynamic(() => import('@/components/flights-explore-map').then(m => m.ExploreMap), { ssr: false })

type Airport = { code: string; city: string; name: string; cc: string; isCity?: boolean; lon?: number; lat?: number }
type MapView = { west: number; south: number; east: number; north: number }

function inMapView(lon: number, lat: number, b: MapView): boolean {
  if (lat < b.south || lat > b.north) return false
  if (b.west <= b.east) return lon >= b.west && lon <= b.east
  return lon >= b.west || lon <= b.east
}

function tripDays(it: ExploreItem): number | null {
  if (!it.dep || !it.ret) return null
  const a = Date.parse(it.dep + 'T00:00:00'), b = Date.parse(it.ret + 'T00:00:00')
  if (!Number.isFinite(a) || !Number.isFinite(b) || b <= a) return null
  return Math.round((b - a) / 86400000)
}
function durLabel(min: number) {
  return min > 0 ? `${Math.floor(min / 60)} h ${String(min % 60).padStart(2, '0')} m` : ''
}

type WikiPhoto = { src: string; alt: string; href: string }

const FREE_LICENSE = /^(public domain|pd(\b|-)|cc0|cc-zero|cc by(?!-nc)|cc-by(?!-nc)|creativecommons|(cc )?attribution|gfdl|copyrighted free use)/i

function commonsFileFromUrl(url: string): string | null {
  if (!/wikimedia\.org\/wikipedia\/commons\//.test(url)) return null
  const path = url.split('?')[0]
  const parts = path.split('/')
  const thumb = parts.indexOf('thumb')
  const file = decodeURIComponent(thumb >= 0 ? parts[thumb + 3] || '' : parts[parts.length - 1] || '')
  return file && !file.startsWith('px-') ? file : null
}

function isFreeLicense(name: string | undefined | null): boolean {
  const s = (name || '').replace(/_/g, ' ').trim()
  if (!s) return false
  if (/fair\s*use|non-?commercial|-nc\b/i.test(s)) return false
  return FREE_LICENSE.test(s)
}

async function licenseIsFree(file: string, signal: AbortSignal): Promise<boolean> {
  const url = `https://commons.wikimedia.org/w/api.php?action=query&titles=${encodeURIComponent('File:' + file)}&prop=imageinfo&iiprop=extmetadata&format=json&origin=*`
  const r = await fetch(url, { signal, headers: { Accept: 'application/json' } })
  if (!r.ok) return false
  const j = await r.json()
  const pages = j?.query?.pages || {}
  const info = Object.values(pages)[0] as { imageinfo?: Array<{ extmetadata?: Record<string, { value?: string }> }> } | undefined
  const meta = info?.imageinfo?.[0]?.extmetadata || {}
  const name = meta.LicenseShortName?.value || meta.License?.value || meta.UsageTerms?.value || ''
  return isFreeLicense(name)
}

const photoCache = new Map<string, WikiPhoto | null>()

async function loadWikiPhoto(city: string, country: string | undefined, signal: AbortSignal): Promise<WikiPhoto | null> {
  const key = city.toLowerCase() + '|' + (country || '').toLowerCase()
  if (photoCache.has(key)) return photoCache.get(key) ?? null
  const titles = [...new Set([city, country ? `${city}, ${country}` : '', country ? `${city} (${country})` : ''].filter(Boolean))]
  for (const title of titles) {
    try {
      const r = await fetch(`https://en.wikipedia.org/api/rest_v1/page/summary/${encodeURIComponent(title)}`, { signal, headers: { Accept: 'application/json' } })
      if (!r.ok) continue
      const j = await r.json()
      if (j.type === 'disambiguation') continue
      const full = j.originalimage?.source || ''
      const thumb = j.thumbnail?.source || ''
      const src = thumb || full
      if (!src) continue
      const file = commonsFileFromUrl(full || thumb)
      if (!file) continue
      if (!(await licenseIsFree(file, signal))) continue
      const photo: WikiPhoto = { src, alt: j.title || city, href: j.content_urls?.desktop?.page || `https://en.wikipedia.org/wiki/${encodeURIComponent(title)}` }
      photoCache.set(key, photo)
      return photo
    } catch {
      if (signal.aborted) return null
    }
  }
  photoCache.set(key, null)
  return null
}

function useWikiPhoto(city?: string, country?: string) {
  const [photo, setPhoto] = useState<WikiPhoto | null>(null)
  useEffect(() => {
    if (!city) { setPhoto(null); return }
    const key = city.toLowerCase() + '|' + (country || '').toLowerCase()
    if (photoCache.has(key)) { setPhoto(photoCache.get(key) ?? null); return }
    const ac = new AbortController()
    loadWikiPhoto(city, country, ac.signal).then(p => { if (!ac.signal.aborted) setPhoto(p) })
    return () => ac.abort()
  }, [city, country])
  return photo
}

function DestThumb({ city, country }: { city: string; country?: string }) {
  const ref = useRef<HTMLDivElement>(null)
  const [on, setOn] = useState(false)
  useEffect(() => {
    const el = ref.current
    if (!el) return
    const io = new IntersectionObserver(([e]) => { if (e.isIntersecting) setOn(true) }, { rootMargin: '120px' })
    io.observe(el)
    return () => io.disconnect()
  }, [])
  const photo = useWikiPhoto(on ? city : undefined, country)
  return (
    <div ref={ref} className="w-16 h-16 shrink-0 rounded-lg bg-muted overflow-hidden">
      {photo ? (
        // eslint-disable-next-line @next/next/no-img-element
        <img src={photo.src} alt="" className="w-full h-full object-cover" />
      ) : null}
    </div>
  )
}

function PriceFigure({ it, money, t, sats, loc, size }: {
  it: ExploreItem
  money: (n: number) => string
  t: (k: FKey, v?: Record<string, string | number>) => string
  sats: number
  loc: string
  size?: 'lg' | 'sm'
}) {
  const titleCls = size === 'sm' ? 'text-base font-bold tabular-nums leading-tight' : 'text-lg font-bold tabular-nums leading-tight'
  const sub = 'text-[11px] text-muted-foreground tabular-nums'
  if (it.uncertain && it.lo && it.hi) {
    return (
      <div className="text-right shrink-0">
        <div className={titleCls}>{money(it.lo)}–{money(it.hi)}</div>
        {sats > 0 && <div className={sub}>≈ {sats.toLocaleString(loc)} sats</div>}
      </div>
    )
  }
  if (!it.e) return null
  return (
    <div className="text-right shrink-0">
      <div className={titleCls}>{t('about', { p: money(it.e) })}</div>
      {it.lo && it.hi ? <div className={sub}>{money(it.lo)}–{money(it.hi)}</div> : null}
      {sats > 0 && <div className={sub}>≈ {sats.toLocaleString(loc)} sats</div>}
    </div>
  )
}


type SheetSnap = 'peek' | 'half' | 'full'

function ExploreSheet({ children, snap, setSnap, detailOpen }: {
  children: ReactNode
  snap: SheetSnap
  setSnap: (s: SheetSnap) => void
  detailOpen?: boolean
}) {
  const { t: ui } = useI18n()
  const ref = useRef<HTMLDivElement>(null)
  const drag = useRef<{ startY: number; startH: number } | null>(null)
  const [h, setH] = useState(0)
  const [dragging, setDragging] = useState(false)

  const maxH = () => {
    const vv = typeof window !== 'undefined' ? (window.visualViewport?.height ?? window.innerHeight) : 600
    const parent = ref.current?.parentElement
    const top = parent ? parent.getBoundingClientRect().top : 0
    const byVv = Math.round(vv - Math.max(0, top))
    const byParent = parent ? parent.clientHeight : byVv
    return Math.max(200, Math.min(byParent, byVv))
  }
  const heights = (max: number) => ({
    peek: Math.min(148, Math.max(120, Math.round(max * 0.2))),
    half: Math.round(max * (detailOpen ? 0.70 : 0.48)),
    full: Math.max(240, max - 8),
  })
  const applySnap = (s: SheetSnap, max = maxH()) => {
    setSnap(s)
    setH(heights(max)[s])
  }

  useEffect(() => {
    if (dragging) return
    const measure = () => applySnap(snap)
    measure()
    window.addEventListener('resize', measure)
    const vv = window.visualViewport
    vv?.addEventListener('resize', measure)
    vv?.addEventListener('scroll', measure)
    return () => {
      window.removeEventListener('resize', measure)
      vv?.removeEventListener('resize', measure)
      vv?.removeEventListener('scroll', measure)
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [snap, detailOpen])

  const onDown = (e: PE<HTMLDivElement>) => {
    if ((e.target as HTMLElement).closest('[data-bl=explore-sheet-scroll]')) return
    e.preventDefault()
    ;(e.currentTarget as HTMLElement).setPointerCapture(e.pointerId)
    drag.current = { startY: e.clientY, startH: h || heights(maxH())[snap] }
    setDragging(true)
  }
  const onMove = (e: PE<HTMLDivElement>) => {
    if (!drag.current) return
    const max = maxH()
    const next = Math.min(max - 4, Math.max(heights(max).peek, drag.current.startH + (drag.current.startY - e.clientY)))
    setH(next)
  }
  const onUp = () => {
    if (!drag.current) return
    const max = maxH()
    const pts = heights(max)
    const cur = h || pts[snap]
    const nearest = (['peek', 'half', 'full'] as SheetSnap[]).reduce((best, s) =>
      Math.abs(pts[s] - cur) < Math.abs(pts[best] - cur) ? s : best, snap)
    drag.current = null
    setDragging(false)
    applySnap(nearest, max)
  }

  return (
    <div
      ref={ref}
      data-bl="explore-sheet"
      data-snap={snap}
      className="sm:hidden absolute left-0 right-0 bottom-0 z-20 flex flex-col rounded-t-2xl border-t bg-background/95 backdrop-blur-md shadow-[0_-8px_30px_rgba(0,0,0,.18)]"
      style={{ height: h || undefined, transition: dragging ? 'none' : 'height 200ms ease' }}
    >
      <div
        data-bl="explore-sheet-handle"
        className="shrink-0 flex flex-col items-center pt-2 pb-1 cursor-grab active:cursor-grabbing touch-none"
        onPointerDown={onDown} onPointerMove={onMove} onPointerUp={onUp} onPointerCancel={onUp}
        role="slider" aria-valuetext={snap} aria-label={ui('a11yResizeResults')}
      >
        <span className="w-10 h-1 rounded-full bg-muted-foreground/40 mb-1" />
      </div>
      <div data-bl="explore-sheet-scroll" className="flex-1 min-h-0 overflow-hidden flex flex-col overscroll-contain">
        {children}
      </div>
    </div>
  )
}

export function ExploreView({ loading, data, region, t, locale, cur, airports, origin, onSeeFlights, airlines }: {
  loading: boolean; data: ExploreResponse | null; region: RegionId | ''
  t: (k: FKey, v?: Record<string, string | number>) => string
  locale: string; cur: string; airports: Airport[]; origin?: Airport | null
  onSeeFlights: (it: ExploreItem, ap: Airport) => void
  airlines?: Record<string, string>
}) {
  const loc = locale === 'pcm' ? 'en' : locale
  const byCode = useMemo(() => new Map(airports.filter(a => !a.isCity).map(a => [a.code, a])), [airports])
  const cityMap = useMemo(() => new Map(airports.filter(a => a.isCity).map(a => [a.code, a])), [airports])
  const regionName = useMemo(() => { try { return new Intl.DisplayNames([loc], { type: 'region' }) } catch { return null } }, [loc])
  const src = data?.currency || cur
  const shown = (n: number) => {
    const v = convertFiat(n, src, cur, data?.rates)
    return v == null ? n : v
  }
  const money = (n: number) => { const x = shown(n); try { return new Intl.NumberFormat(loc, { style: 'currency', currency: cur, maximumFractionDigits: 0 }).format(x) } catch { return `${Math.round(x)} ${cur}` } }
  const day = (s: string) => s ? new Intl.DateTimeFormat(loc, { day: 'numeric', month: 'short' }).format(new Date(+s.slice(0, 4), +s.slice(5, 7) - 1, +s.slice(8, 10))) : ''

  const [stops, setStops] = useState<'any' | '0' | '1'>('any')
  const [trip, setTrip] = useState<'' | 'weekend' | 'week' | '2weeks' | '1month'>('')
  const [month, setMonth] = useState('')
  const [regionF, setRegionF] = useState<RegionId | ''>(region)
  const [maxP, setMaxP] = useState(0)
  const [selected, setSelected] = useState<string | null>(null)
  const [sheetSnap, setSheetSnap] = useState<SheetSnap>('half')
  const [hovered, setHovered] = useState<string | null>(null)
  const [rail, setRail] = useState<HTMLElement | null>(null)
  const [sheetH, setSheetH] = useState(0)
  const [mapView, setMapView] = useState<MapView | null>(null)
  useEffect(() => {
    const mq = window.matchMedia('(min-width: 640px)')
    const sync = () => setRail(mq.matches ? document.getElementById('explore-desktop-rail') : null)
    sync()
    mq.addEventListener('change', sync)
    return () => mq.removeEventListener('change', sync)
  }, [data])
  useEffect(() => {
    const measure = () => {
      if (window.matchMedia('(min-width: 640px)').matches) { setSheetH(0); return }
      const s = document.querySelector('[data-bl=explore-sheet]') as HTMLElement | null
      setSheetH(s && s.offsetParent !== null ? Math.round(s.getBoundingClientRect().height) : 0)
    }
    measure()
    const s = document.querySelector('[data-bl=explore-sheet]')
    const ro = typeof ResizeObserver !== 'undefined' && s ? new ResizeObserver(measure) : null
    if (ro && s) ro.observe(s)
    window.addEventListener('resize', measure)
    return () => { ro?.disconnect(); window.removeEventListener('resize', measure) }
  }, [sheetSnap, data])
  const selectedRef = useRef<string | null>(null)
  selectedRef.current = selected

  useEffect(() => { setRegionF(region) }, [region])

  const destFromHash = () => {
    if (typeof window === 'undefined') return null
    const m = window.location.hash.match(/^#dest=([A-Za-z0-9*]{2,8})$/)
    return m ? m[1].toUpperCase() : null
  }
  const openDest = (id: string) => {
    setSelected(id)
    if (typeof window === 'undefined') return
    if (destFromHash() === id) return
    const url = window.location.pathname + window.location.search + '#dest=' + id
    history.pushState({ ...(history.state || {}), blExploreDest: id }, '', url)
  }
  const closeDest = () => {
    setSelected(null)
    if (typeof window === 'undefined') return
    if (destFromHash()) history.back()
  }

  useEffect(() => {
    const sync = () => {
      const d = destFromHash()
      setSelected(d)
    }
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && selectedRef.current) {
        e.preventDefault()
        closeDest()
      }
    }
    window.addEventListener('hashchange', sync)
    window.addEventListener('popstate', sync)
    window.addEventListener('keydown', onKey)
    const initial = destFromHash()
    if (initial) setSelected(initial)
    return () => {
      window.removeEventListener('hashchange', sync)
      window.removeEventListener('popstate', sync)
      window.removeEventListener('keydown', onKey)
    }
  }, [])

  const all = useMemo(() => {
    const out: Array<{ it: ExploreItem; ap: Airport }> = []
    for (const it of data?.items || []) {
      const ap = cityMap.get(it.d) || byCode.get(it.a) || byCode.get(it.d)
      if (!ap) continue
      out.push({ it, ap })
    }
    out.sort((x, y) => {
      const xe = x.it.e, ye = y.it.e
      if (xe != null && ye != null) return xe - ye
      if (xe != null) return -1
      if (ye != null) return 1
      return x.it.p - y.it.p
    })
    return out
  }, [data, byCode, cityMap])

  const months = useMemo(() => {
    const s = new Set<string>()
    for (const { it } of all) if (it.dep) s.add(it.dep.slice(0, 7))
    return [...s].sort()
  }, [all])

  const priced = all.filter(x => x.it.e)
  const maxAvail = priced.length ? Math.max(...priced.map(x => x.it.e as number)) : 0

  const filtered = useMemo(() => {
    return all.filter(({ it, ap }) => {
      if (regionF && regionOfCountry(ap.cc) !== regionF) return false
      if (stops === '0' && it.n !== 0) return false
      if (stops === '1' && it.n > 1) return false
      if (month && !it.dep.startsWith(month)) return false
      const td = tripDays(it)
      if (trip === 'weekend' && !(td !== null && td >= 2 && td <= 4)) return false
      if (trip === 'week' && !(td !== null && td >= 6 && td <= 9)) return false
      if (trip === '2weeks' && !(td !== null && td >= 13 && td <= 16)) return false
      if (trip === '1month' && !(td !== null && td >= 28 && td <= 31)) return false
      if (maxP > 0 && it.e && it.e > maxP) return false
      return true
    })
  }, [all, regionF, stops, month, trip, maxP])

  const visible = useMemo(() => {
    if (!mapView) return filtered
    return filtered.filter(({ ap }) => ap.lon != null && ap.lat != null && inMapView(ap.lon, ap.lat, mapView))
  }, [filtered, mapView])

  // List stays short; map pins use the full filtered set so panning off the cheapest routes still shows fares.
  const cards = useMemo(() => visible.slice(0, 80), [visible])

  const tones = useMemo(() => {
    const vals = visible.map(c => c.it.e).filter((n): n is number => n != null).sort((a, b) => a - b)
    if (vals.length < 3) return (_n: number) => 1 as 0 | 1 | 2
    const lo = vals[Math.floor(vals.length / 3) - 1] ?? vals[0]
    const hi = vals[Math.ceil((vals.length * 2) / 3)] ?? vals[vals.length - 1]
    return (n: number): 0 | 1 | 2 => (n <= lo ? 0 : n >= hi ? 2 : 1)
  }, [visible])

  const pins: ExplorePin[] = useMemo(() => {
    const out: ExplorePin[] = []
    if (origin && origin.lon != null && origin.lat != null) out.push({ id: 'origin', name: origin.city, lon: origin.lon, lat: origin.lat, origin: true, tone: 1 })
    for (const { it, ap } of filtered) {
      const lon = ap.lon, lat = ap.lat
      if (lon == null || lat == null) continue
      const label = it.uncertain && it.lo && it.hi
        ? `${money(it.lo)}–${money(it.hi)}`
        : it.e ? money(it.e) : ''
      out.push({ id: it.d, name: ap.city, lon, lat, label, tone: it.e ? tones(it.e) : 1, sort: it.e ?? it.p })
    }
    return out
  }, [filtered, origin, tones, cur, loc])

  const pick = (id: string) => {
    const hit = cards.find(c => c.it.d === id)
    if (hit) {
      openDest(hit.it.d)
      setSheetSnap(s => s === 'full' ? 'full' : 'half')
    }
  }

  const selCard = cards.find(c => c.it.d === selected) || null
  useEffect(() => {
    if (selCard) setSheetSnap(s => s === 'full' ? 'full' : 'half')
  }, [selCard ? selCard.it.d : ''])
  const country = selCard && selCard.ap.cc && regionName ? (regionName.of(selCard.ap.cc) || '') : ''
  const photo = useWikiPhoto(selCard?.ap.city, country || undefined)

  const sel = 'h-8 sm:h-7 rounded-full border border-input bg-background/95 px-2.5 sm:px-2 text-sm sm:text-xs font-medium outline-none hover:bg-accent cursor-pointer shadow-sm'

  if (loading) return <p className="absolute inset-0 flex items-center justify-center text-sm text-muted-foreground bg-background/40" aria-live="polite">{t('loading')}…</p>
  if (!data) return null
  if (data.error) return <p className="absolute top-36 left-0 right-0 text-center text-sm text-muted-foreground">{data.error === 'busy' ? t('busy') : t('unavailable')}</p>
  if (!all.length) return <p className="absolute top-36 left-0 right-0 text-center text-sm text-muted-foreground">{t('noPrices')}</p>

  const satsOf = (it: ExploreItem) => it.e ? (fiatToSats(it.e, src, data.rates || (data.rate ? { [src]: data.rate } : {})) || (data.rate ? Math.round((it.e / data.rate) * 1e8) : 0)) : 0


  const filterRow = (
        <div className="flex flex-wrap items-center gap-1 px-3 sm:px-2 mb-1.5">
          <select aria-label={t('stopsFilter')} value={stops} onChange={e => setStops(e.target.value as 'any' | '0' | '1')} className={sel}>
            <option value="any">{t('anyStops')}</option>
            <option value="0">{t('nonstopOnly')}</option>
            <option value="1">{t('upTo1')}</option>
          </select>
          <select aria-label={t('tripLength')} value={trip} onChange={e => setTrip(e.target.value as typeof trip)} className={sel}>
            <option value="">{t('tripLength')}</option>
            <option value="weekend">{t('weekend')}</option>
            <option value="week">{t('week')}</option>
            <option value="2weeks">{t('twoWeeks')}</option>
            <option value="1month">{t('oneMonth')}</option>
          </select>
          <select aria-label={t('month')} value={month} onChange={e => setMonth(e.target.value)} className={sel}>
            <option value="">{t('next6')}</option>
            {months.map(m => <option key={m} value={m}>{m}</option>)}
          </select>
          <select aria-label={t('to')} value={regionF} onChange={e => setRegionF(e.target.value as RegionId | '')} className={sel}>
            <option value="">{t('anywhere')}</option>
            {REGIONS.map(r => <option key={r} value={r}>{t(r)}</option>)}
          </select>
          {maxAvail > 0 && (
            <label className="inline-flex items-center gap-2 text-xs text-muted-foreground px-1.5 py-1 rounded-full border bg-background/95 shadow-sm">
              <span className="whitespace-nowrap">{t('maxPrice')}</span>
              <input type="range" min={0} max={Math.ceil(maxAvail / 10) * 10} step={10} value={maxP || Math.ceil(maxAvail / 10) * 10}
                onChange={e => { const v = Number(e.target.value); setMaxP(v >= maxAvail ? 0 : v) }}
                className="w-20 accent-primary" />
              <span className="tabular-nums w-14">{maxP ? money(maxP) : '—'}</span>
            </label>
          )}
        </div>
  )

  const destPanel = () => (
          <div className="flex-1 min-h-0 overflow-hidden flex flex-col rounded-2xl sm:rounded-none sm:border-0 sm:border-t">
          {selCard ? (
            <div className="flex-1 min-h-0 overflow-hidden flex flex-col" data-bl="explore-dest-detail">
              <div className="flex-1 min-h-0 overflow-auto">
              <div className="relative">
                {photo ? (
                  <a href={photo.href} target="_blank" rel="noopener noreferrer" className="block">
                    {/* eslint-disable-next-line @next/next/no-img-element */}
                    <img src={photo.src} alt={photo.alt} className="w-full h-24 sm:h-36 object-cover" />
                  </a>
                ) : <div className="h-8" />}
                <button type="button" onClick={closeDest} className="absolute top-2 left-2 rounded-full bg-background/90 border px-2.5 py-1 text-xs font-medium shadow-sm">{t('backToMap')}</button>
                <button type="button" onClick={closeDest} aria-label={t('close')} className="absolute top-2 right-2 rounded-full bg-background/90 border h-7 w-7 text-sm font-medium leading-none shadow-sm">×</button>
              </div>
              <div className="p-3 pb-2">
                <div className="flex items-start justify-between gap-3">
                  <div className="min-w-0">
                    <div className="font-semibold text-lg truncate">{selCard.ap.city}</div>
                    <div className="text-sm text-muted-foreground truncate">{country}</div>
                  </div>
                  <PriceFigure it={selCard.it} money={money} t={t} sats={satsOf(selCard.it)} loc={loc} />
                </div>
                <div className="text-xs text-muted-foreground mt-1">
                  {[day(selCard.it.dep) + (selCard.it.ret ? ` – ${day(selCard.it.ret)}` : ''), selCard.it.n === 0 ? t('direct') : selCard.it.n === 1 ? t('stop') : t('stops', { n: selCard.it.n }), durLabel(selCard.it.dur || 0)].filter(Boolean).join(' · ')}
                </div>
                <p className="text-[11px] text-muted-foreground mt-2">{t('approx')} · {t('travalaMay')}</p>
                {photo ? <p className="text-[10px] text-muted-foreground mt-1"><a href={photo.href} target="_blank" rel="noopener noreferrer" className="underline-offset-2 hover:underline">Wikipedia</a></p> : null}
              </div>
              </div>
              <div data-bl="explore-see-flights-wrap" className="sticky bottom-0 shrink-0 z-10 border-t bg-background/95 backdrop-blur-md px-3 pt-2" style={{ paddingBottom: 'max(0.5rem, env(safe-area-inset-bottom, 0px))' }}>
                <button type="button" data-bl="explore-see-flights" onClick={() => {
                    if (typeof window !== 'undefined' && destFromHash()) {
                      const url = window.location.pathname + window.location.search
                      history.replaceState({ ...(history.state || {}), blExploreDest: undefined }, '', url)
                    }
                    setSelected(null)
                    onSeeFlights(selCard.it, selCard.ap)
                  }}
                  className="w-full rounded-full bg-primary text-primary-foreground hover:bg-primary/90 h-10 text-sm font-semibold">
                  {t('seeFlights')}
                </button>
              </div>
            </div>
          ) : cards.length === 0 ? (
              <p className="px-3 py-6 text-sm text-muted-foreground">{t('noPrices')}</p>
          ) : (
            <ul className="overflow-auto divide-y overscroll-contain">
              {cards.map(({ it, ap }) => {
                const ctry = ap.cc && regionName ? regionName.of(ap.cc) : ''
                const stopsL = it.n === 0 ? t('direct') : it.n === 1 ? t('stop') : t('stops', { n: it.n })
                return (
                  <li key={it.d}>
                    <button type="button" onClick={() => { openDest(it.d); setSheetSnap(s => s === 'full' ? 'full' : 'half') }} data-bl="explore-card"
                      onMouseEnter={() => setHovered(it.d)} onMouseLeave={() => setHovered(h => h === it.d ? null : h)}
                      className={`w-full text-left p-2 hover:bg-accent transition-colors ${(hovered === it.d || selected === it.d) ? 'bg-accent' : ''}`}>
                      <div className="flex items-start gap-2.5">
                        <DestThumb city={ap.city} country={ctry || undefined} />
                        <div className="min-w-0 flex-1">
                          <div className="font-semibold truncate">{ap.city}</div>
                          <div className="text-xs text-muted-foreground truncate">{day(it.dep)}{it.ret ? ` – ${day(it.ret)}` : ''}</div>
                          <div className="text-xs text-muted-foreground leading-tight mt-0.5 line-clamp-2">
                            {[airlines?.[it.airline || ''] || it.airline, stopsL, durLabel(it.dur || 0)].filter(Boolean).join(' · ')}
                          </div>
                        </div>
                        <div className="text-sm font-semibold tabular-nums shrink-0 pt-0.5">
                          {it.uncertain && it.lo && it.hi ? <span className="flex flex-col items-end leading-tight whitespace-nowrap"><span>{money(it.lo)}–</span><span>{money(it.hi)}</span></span> : it.e ? <span className="whitespace-nowrap">{money(it.e)}</span> : ''}
                        </div>
                      </div>
                    </button>
                  </li>
                )
              })}
            </ul>
          )}
          </div>
  )

  const mobile = typeof window !== 'undefined' && window.innerWidth < 640
  const paneH = typeof document !== 'undefined' ? (document.querySelector('[data-bl=explore-map-pane]') as HTMLElement | null)?.clientHeight || (typeof window !== 'undefined' ? window.innerHeight : 600) : 600
  const padBottom = mobile ? Math.min(Math.max(sheetH, Math.round(paneH * 0.48)) + 12, Math.max(80, paneH - 144)) : 32
  const mapPad = mobile ? { top: 64, bottom: padBottom, left: 20, right: 20 } : { top: 24, bottom: 32, left: 24, right: 24 }

  return (
    <section className="absolute inset-0">
      <div className="absolute inset-0 z-0">
        <ExploreMap pins={pins} onPick={pick} bare selectedId={selected || undefined} hoveredId={hovered || undefined}
          coverTop={mobile ? 56 : 0}
          coverBottom={sheetH}
          fitPadding={mapPad}
          onViewChange={setMapView}
          className="h-full w-full" />
      </div>

      {rail ? createPortal(
            <div className="flex flex-col h-full min-h-0">
              {filterRow}
              <p className="px-1 pb-1 text-[11px] text-muted-foreground">{t('approx')} · {t('travalaMay')}</p>
              {destPanel()}
            </div>,
            rail) : null}
      <ExploreSheet snap={sheetSnap} setSnap={setSheetSnap} detailOpen={!!selCard}>
        {sheetSnap === 'peek' ? null : filterRow}
        {sheetSnap === 'peek' && !selCard ? (
          <button type="button" data-bl="explore-sheet-peek" onClick={() => setSheetSnap('half')}
            className="w-full text-left px-4 pb-3">
            <div className="font-semibold text-sm">{cards.length ? `${cards[0].ap.city}` : t('noPrices')}</div>
            <div className="text-xs text-muted-foreground">{cards.length ? (cards[0].it.e ? money(cards[0].it.e) : '') : ''}</div>
          </button>
        ) : destPanel()}
      </ExploreSheet>
    </section>
  )
}
