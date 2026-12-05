'use client'

import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { ArrowLeftRight, ArrowRight, CalendarDays, Globe2, MapPin, Minus, Plane, PlaneLanding, PlaneTakeoff, Plus, Search, User } from 'lucide-react'
import type { DateRange } from 'react-day-picker'
import { FlightsCalendar } from '@/components/flights-calendar'
import { LanguageSwitcher } from '@/components/language-switcher'
import { ExploreView } from '@/components/flights-explore'
import { isTravalaBookable } from '@/lib/flights-travala-carriers'
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover'
import { flightsT, type FKey } from '@/lib/flights-i18n'
import {
  CURRENCIES, REGIONS, regionOfCountry, travalaUrl, validQuery, wrapTemplate,
  type Cabin, type CalendarResponse, type ExploreItem, type ExploreResponse, type FlightQuery, type FlightRow, type PricesResponse, type RegionId,
} from '@/lib/flights'
import { convertFiat, fiatToSats } from '@/lib/money'
import { BetaPill } from '@/components/beta-pill'
import { useI18n } from '@/components/i18n-provider'

type Airport = {
  code: string; city: string; name: string; cc: string
  major?: number
  isCity?: boolean      // city-level entry (metro code such as LON, STO, PAR): searches all of its airports
  isArea?: boolean      // country or US state: Sweden / California = all listed airports
  aps?: string[]        // airports of a city entry
  grp?: string          // city code of a multi-airport city this airport belongs to
  alias?: string[]      // normalised local / alternate names
  lon?: number; lat?: number
}

const NORM_MAP: Record<string, string> = { 'ø': 'o', 'æ': 'ae', 'œ': 'oe', 'ß': 'ss', 'ł': 'l', 'đ': 'd', 'ı': 'i', 'ð': 'd', 'þ': 'th' }
/** Same normalisation as tools/build_flights_geo.py: lowercase, diacritics stripped, punctuation to spaces. */
export function normFlights(s: string): string {
  const t = s.toLowerCase().normalize('NFKD').replace(/\p{M}+/gu, '').replace(/[øæœßłđıðþ]/g, c => NORM_MAP[c] || c)
  return t.replace(/[^\p{L}\p{N}_ ]+/gu, ' ').replace(/\s+/g, ' ').trim()
}
type Pay = Array<'lightning' | 'onchain'>

const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
const fromIso = (s: string) => { const [y, m, d] = s.split('-').map(Number); return new Date(y, m - 1, d) }

/** Ensure the map-pin fare is present in the option list (same estimate, dates, currency). */
function mergeExploreSeed(rows: FlightRow[], seed: ExploreItem, from: string, to: string): FlightRow[] {
  const se = seed.e
  if (se == null || se <= 0) return rows
  if (seed.airline && !isTravalaBookable(seed.airline)) return rows
  const dep = (seed.dep || '').slice(0, 10)
  const already = rows.some(r => r.e != null && Math.abs((r.e as number) - se) < 1)
  if (already) return rows
  const row: FlightRow = {
    origin: from, destination: seed.a || seed.d || to, airline: (seed.airline || '').toUpperCase(),
    price: seed.p, e: seed.e, lo: seed.lo, hi: seed.hi, uncertain: seed.uncertain,
    departAt: dep, returnAt: (seed.ret || '').slice(0, 10), foundAt: (seed.f || '').slice(0, 10),
    flight: '', transfers: seed.n || 0, returnTransfers: 0, durationTo: seed.dur || 0, durationBack: 0, link: '',
  }
  return [row, ...rows].sort((a, b) => (a.e ?? a.price) - (b.e ?? b.price))
}

const addDays = (d: Date, n: number) => { const x = new Date(d); x.setDate(x.getDate() + n); return x }
const today0 = () => { const d = new Date(); d.setHours(0, 0, 0, 0); return d }

let airportsP: Promise<Airport[]> | null = null
function loadAirports(): Promise<Airport[]> {
  if (!airportsP) {
    airportsP = Promise.all([
      fetch('/flights/airports.json').then(r => r.json()) as Promise<Array<[string, string, string, string, number]>>,
      fetch('/flights/geo.json').then(r => r.json()).catch(() => ({ c: [], k: {}, a: {}, xy: {} })) as Promise<{ c: Array<[string, string, string, string[]]>; k: Record<string, string>; a: Record<string, string>; xy?: Record<string, [number, number]> }>,
      fetch('/flights/areas.json').then(r => r.json()).catch(() => ({ areas: {} })) as Promise<{ areas: Record<string, { kind: string; cc: string; name: string; aliases?: string[]; origins: string[] }> }>,
    ]).then(([rows, geo, areaFile]) => {
      const multi = new Set(geo.c.map(c => c[0]))
      const al = (code: string) => { const x = geo.a[geo.k[code] || code]; return x ? x.split('|') : undefined }
      const xy = geo.xy || {}
      const coord = (code: string) => { const c = xy[geo.k[code] || code] || xy[code]; return c ? { lon: c[0], lat: c[1] } : {} }
      const aps = rows.map(r => ({ code: r[0], city: r[1], name: r[2], cc: r[3], major: r[4], grp: geo.k[r[0]] && multi.has(geo.k[r[0]]) ? geo.k[r[0]] : undefined, alias: al(r[0]), ...coord(r[0]) }) as Airport)
      const cities = geo.c.map(c => ({ code: c[0], city: c[1], name: '', cc: c[2], major: 1, isCity: true, aps: c[3], alias: geo.a[c[0]] ? geo.a[c[0]].split('|') : undefined, ...coord(c[0]) }) as Airport)
      const areas = Object.entries(areaFile.areas || {}).map(([k, v]) => ({
        code: '*' + k, city: v.name, name: v.kind === 'state' ? v.cc : '', cc: v.cc, major: 1, isCity: true, isArea: true,
        aps: v.origins, alias: (v.aliases || []).map(s => s.toLowerCase()),
      }) as Airport)
      return [...areas, ...cities, ...aps]
    }).catch(() => { airportsP = null; return [] })
  }
  return airportsP
}

function rank(list: Airport[], q: string): Airport[] {
  const s = normFlights(q)
  if (!s) return list.filter(a => a.major && !a.isArea && (a.isCity || !a.grp)).slice(0, 8)
  const scored: Array<[number, Airport]> = []
  for (const a of list) {
    const city = normFlights(a.city), name = normFlights(a.name), code = a.code.toLowerCase()
    let sc = 0
    const al = a.alias || []
    if (code === s) sc = 100
    else if (city === s) sc = 90
    else if (al.includes(s)) sc = 88
    else if (city.startsWith(s)) sc = 80
    else if (al.some(x => x.startsWith(s))) sc = 78
    else if (name && (name.startsWith(s) || name.split(' ').some(w => w.startsWith(s)))) sc = 60
    else if (s.length >= 3 && (city.includes(s) || (name && name.includes(s)) || al.some(x => x.includes(s)))) sc = 30
    else if (code.startsWith(s)) sc = 20
    if (!sc) continue
    scored.push([sc + (a.major ? 15 : 0) + (a.isArea ? 18 : a.isCity ? 10 : 0), a])
  }
  scored.sort((x, y) => y[0] - x[0] || x[1].city.localeCompare(y[1].city) || (x[1].isCity ? -1 : 1))
  return scored.slice(0, 10).map(x => x[1])
}

const isRegionDest = (a: Airport | null) => !!a && (a.code === '*any' || (REGIONS as readonly string[]).includes(a.code.slice(1)))
const isArea = (a: Airport | null) => !!a && !!a.isArea
const isSpecial = (a: Airport | null) => isRegionDest(a)


function AirportField({ label, icon, value, onPick, airports, extra, cityLabel }: {
  label: string; icon: React.ReactNode; value: Airport | null; onPick: (a: Airport) => void; airports: Airport[]; extra?: Airport[]; cityLabel: (city: string) => string
}) {
  const [text, setText] = useState('')
  const [open, setOpen] = useState(false)
  const [hi, setHi] = useState(0)
  const [focused, setFocused] = useState(false)
  const shown = focused ? text : value ? (isSpecial(value) ? value.city : value.isCity ? cityLabel(value.city) : `${value.city} (${value.code})`) : ''
  const options = useMemo(() => {
    if (!open) return []
    const q = normFlights(text)
    const ex = (extra || []).filter(e => !q || normFlights(e.city).includes(q))
    return [...ex, ...rank(airports, text)].slice(0, 12)
  }, [open, airports, text, extra])
  const choose = (a: Airport) => { onPick(a); setOpen(false); setText(''); setFocused(false); (document.activeElement as HTMLElement | null)?.blur?.() }
  return (
    <div className="relative flex-1 min-w-0">
      <div className="flex items-center gap-2 rounded-lg border border-input bg-background px-3 h-14 focus-within:border-foreground focus-within:ring-1 focus-within:ring-foreground">
        <span className="text-muted-foreground shrink-0">{icon}</span>
        <div className="flex-1 min-w-0">
          <label className="block text-[11px] leading-none text-muted-foreground mb-0.5">{label}</label>
          <input
            value={shown}
            placeholder={label}
            autoComplete="off" autoCorrect="off" spellCheck={false} role="combobox" aria-expanded={open} aria-label={label}
            className="w-full bg-transparent text-base font-medium outline-none placeholder:text-muted-foreground/70 truncate"
            onFocus={e => { setFocused(true); setText(''); setOpen(true); setHi(0); e.currentTarget.select() }}
            onBlur={() => { setTimeout(() => { setOpen(false); setFocused(false) }, 120) }}
            onChange={e => { setText(e.target.value); setOpen(true); setHi(0) }}
            onKeyDown={e => {
              if (e.key === 'ArrowDown') { e.preventDefault(); setHi(h => Math.min(h + 1, options.length - 1)) }
              else if (e.key === 'ArrowUp') { e.preventDefault(); setHi(h => Math.max(h - 1, 0)) }
              else if (e.key === 'Enter' && options[hi]) { e.preventDefault(); choose(options[hi]) }
              else if (e.key === 'Escape') setOpen(false)
            }}
          />
        </div>
      </div>
      {open && options.length > 0 && (
        <ul role="listbox" className="absolute z-40 left-0 right-0 mt-1 max-h-80 overflow-auto rounded-lg border bg-popover text-popover-foreground shadow-lg">
          {options.map((a, i) => (
            <li key={(a.isCity ? 'c:' : '') + a.code} role="option" aria-selected={i === hi}
              onMouseDown={e => { e.preventDefault(); choose(a) }} onMouseEnter={() => setHi(i)}
              className={`flex items-center gap-3 px-3 py-2.5 cursor-pointer ${i === hi ? 'bg-accent' : ''}`}>
              {isSpecial(a) ? <Globe2 className="h-4 w-4 text-muted-foreground shrink-0" /> : a.isCity ? <MapPin className="h-4 w-4 text-muted-foreground shrink-0" /> : <Plane className="h-4 w-4 text-muted-foreground shrink-0" />}
              <span className="min-w-0 flex-1">
                <span className="block text-sm font-medium truncate">{a.isCity ? cityLabel(a.city) : a.city}{a.cc ? `, ${a.cc}` : ''}</span>
                {a.isCity ? <span className="block text-xs text-muted-foreground truncate">{(a.aps || []).join(', ')}</span> : a.name ? <span className="block text-xs text-muted-foreground truncate">{a.name}</span> : null}
              </span>
              {isSpecial(a) || a.isArea ? null : <span className="text-xs font-semibold tabular-nums">{a.code}</span>}
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

function Stepper({ label, value, min, max, onChange }: { label: string; value: number; min: number; max: number; onChange: (n: number) => void }) {
  return (
    <div className="flex items-center justify-between py-2">
      <span className="text-sm font-medium">{label}</span>
      <div className="flex items-center gap-3">
        <button type="button" aria-label={`− ${label}`} disabled={value <= min} onClick={() => onChange(value - 1)}
          className="h-8 w-8 rounded-full border flex items-center justify-center disabled:opacity-30 hover:bg-accent"><Minus className="h-4 w-4" /></button>
        <span className="w-4 text-center text-sm tabular-nums">{value}</span>
        <button type="button" aria-label={`+ ${label}`} disabled={value >= max} onClick={() => onChange(value + 1)}
          className="h-8 w-8 rounded-full border flex items-center justify-center disabled:opacity-30 hover:bg-accent"><Plus className="h-4 w-4" /></button>
      </div>
    </div>
  )
}

const selectCls = 'h-9 rounded-full border border-input bg-background px-3 text-sm font-medium outline-none hover:bg-accent focus:ring-1 focus:ring-foreground cursor-pointer'

function PayBadges({ pay }: { pay: Pay }) {
  const { t } = useI18n()
  if (!pay.length) return null
  return (
    <span className="inline-flex gap-1">
      {pay.includes('lightning') && <span className="rounded-full bg-[#F5B000] text-[#111] px-2 py-0.5 text-[10px] font-semibold">{t('lightning')}</span>}
      {pay.includes('onchain') && <span className="rounded-full bg-[#1E3A8A] text-white px-2 py-0.5 text-[10px] font-semibold">{t('onchain')}</span>}
    </span>
  )
}


function displayAmount(n: number, from: string | undefined, to: string, rates?: Record<string, number> | null): number {
  const v = convertFiat(n, from || to, to, rates)
  return v == null ? n : v
}
function formatMoney(n: number, cur: string, locale: string) {
  const loc = locale === 'pcm' ? 'en' : locale
  try { return new Intl.NumberFormat(loc, { style: 'currency', currency: cur, maximumFractionDigits: 0 }).format(n) } catch { return `${Math.round(n)} ${cur}` }
}

export function FlightsSearch(props: {
  travalaTemplate: string; travalaPay: Pay
  pricesEnabled: boolean; defaultCurrency: string; routes: Array<[string, string]>; locale: string
}) {
  const { locale, routes } = props
  const t = useMemo(() => flightsT(locale), [locale])
  const [airports, setAirports] = useState<Airport[]>([])
  const [airlines, setAirlines] = useState<Record<string, string>>({})
  const [trip, setTrip] = useState<'return' | 'oneway'>('return')
  const [adults, setAdults] = useState(1)
  const [children, setChildren] = useState(0)
  const [infants, setInfants] = useState(0)
  const [cabin, setCabin] = useState<Cabin>('economy')
  const [cur, setCur] = useState(props.defaultCurrency)
  const [from, setFrom] = useState<Airport | null>(null)
  const [to, setTo] = useState<Airport | null>(null)
  const [range, setRange] = useState<DateRange | undefined>(() => ({ from: addDays(today0(), 30), to: addDays(today0(), 37) }))
  const [dateOpen, setDateOpen] = useState(false)
  const [err, setErr] = useState('')
  const [loading, setLoading] = useState(false)
  const [prices, setPrices] = useState<PricesResponse | null>(null)
  const [query, setQuery] = useState<FlightQuery | null>(null)
  const homeSet = useRef(false)
  const [touched, setTouched] = useState(false)
  const [searchOpen, setSearchOpen] = useState(false)
  const [picking, setPicking] = useState<'depart' | 'return'>('depart')
  const [calMonth, setCalMonth] = useState<Date>(() => { const d = today0(); d.setDate(1); return d })
  const [wide, setWide] = useState(true)
  const [cal, setCal] = useState<{ key: string; days: Record<string, number>; est: Record<string, number>; loaded: string[]; currency?: string; rates?: Record<string, number> }>({ key: '', days: {}, est: {}, loaded: [] })
  const [retCal, setRetCal] = useState<{ key: string; days: Record<string, number>; est: Record<string, number>; currency?: string; rates?: Record<string, number> }>({ key: '', days: {}, est: {} })
  const [explore, setExplore] = useState<ExploreResponse | null>(null)
  const [exploreFor, setExploreFor] = useState<{ from: Airport; region: RegionId | '' } | null>(null)
  const anywhereOpts = useMemo<Airport[]>(() => [
    { code: '*any', city: t('anywhere'), name: '', cc: '' },
    ...REGIONS.map(r => ({ code: '*' + r, city: t(r), name: '', cc: '' })),
  ], [t])

  useEffect(() => {
    loadAirports().then(setAirports)
    fetch('/flights/airlines.json').then(r => r.json()).then(setAirlines).catch(() => {})
  }, [])
  useEffect(() => {
    if (homeSet.current || !airports.length) return
    homeSet.current = true
    const home = routes[0]?.[0]
    const a = airports.find(x => x.code === home && !x.isCity)
    const c = a?.grp ? airports.find(x => x.isCity && x.code === a.grp) : undefined
    if (a) setFrom(c || a)
  }, [airports, routes])

  // airport code -> city entry when the airport belongs to a multi-airport city (city-level search is the default)
  const byCode = useCallback((c: string) => {
    const a = airports.find(x => x.code === c && !x.isCity)
    const city = a?.grp ? airports.find(x => x.isCity && x.code === a.grp) : undefined
    return city || a || null
  }, [airports])
  const cityLabel = useCallback((city: string) => t('allAirports', { city }), [t])
  const swap = () => { if (isRegionDest(to) || isArea(from)) return; setFrom(to); setTo(from) }
  useEffect(() => {
    const mq = window.matchMedia('(min-width: 640px)')
    const f = () => setWide(mq.matches)
    f(); mq.addEventListener('change', f)
    return () => mq.removeEventListener('change', f)
  }, [])
  const monthsShown = wide ? 2 : 1
  const exploring = !!exploreFor
  const formRef = useRef<HTMLElement | null>(null)
  const [mapTop, setMapTop] = useState(64)
  useEffect(() => {
    if (!exploring) {
      document.body.classList.remove('flights-explore-full')
      return
    }
    document.body.classList.add('flights-explore-full')
    const header = document.querySelector('header')
    const update = () => {
      const vv = window.visualViewport?.height ?? window.innerHeight
      document.documentElement.style.setProperty('--app-dvh', Math.round(vv) + 'px')
      setMapTop(header ? Math.round(header.getBoundingClientRect().bottom) : 64)
      const rail = document.querySelector('[data-bl=explore-rail]') as HTMLElement | null
      const bar = document.querySelector('[data-bl=explore-summary]') as HTMLElement | null
      if (rail && rail.offsetParent !== null) {
        document.documentElement.style.setProperty('--explore-form-h', '0px')
      } else {
        const h = (bar && bar.offsetParent !== null) ? Math.round(bar.getBoundingClientRect().height + 8) : 56
        document.documentElement.style.setProperty('--explore-form-h', h + 'px')
      }
    }
    update()
    const ro = typeof ResizeObserver !== 'undefined' && formRef.current ? new ResizeObserver(update) : null
    if (ro && formRef.current) ro.observe(formRef.current)
    window.addEventListener('resize', update)
    const vv = window.visualViewport
    vv?.addEventListener('resize', update)
    vv?.addEventListener('scroll', update)
    return () => {
      document.body.classList.remove('flights-explore-full')
      document.documentElement.style.removeProperty('--explore-form-h')
      document.documentElement.style.removeProperty('--app-dvh')
      window.removeEventListener('resize', update)
      vv?.removeEventListener('resize', update)
      vv?.removeEventListener('scroll', update)
      ro?.disconnect()
    }
  }, [exploring])

  const ymOf = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}`
  const calKey = from && to && !isSpecial(to) ? `${from.code}${to.code}|${trip}` : ''
  // price calendar: cached fares for the visible months (admin API, 15 min cache); a day without data stays blank
  useEffect(() => {
    if (!dateOpen || !calKey || !props.pricesEnabled || !from || !to || picking === 'return') return
    const want: string[] = []
    for (let i = 0; i < monthsShown; i++) want.push(ymOf(new Date(calMonth.getFullYear(), calMonth.getMonth() + i, 1)))
    const have = cal.key === calKey ? cal.loaded : []
    const need = want.filter(m => !have.includes(m))
    if (!need.length) return
    let dead = false
    const p = new URLSearchParams({ mode: 'calendar', from: from.code, to: to.code, months: need.join(','), trip, cur })
    fetch('/api/flights/prices?' + p.toString()).then(r => r.json()).then((j: CalendarResponse) => {
      if (dead || !j.days) return
      setCal(c => c.key === calKey ? { key: calKey, days: { ...c.days, ...j.days }, est: { ...c.est, ...(j.est || {}) }, loaded: [...c.loaded, ...need], currency: j.currency || c.currency, rates: j.rates || c.rates } : { key: calKey, days: { ...j.days }, est: { ...(j.est || {}) }, loaded: need, currency: j.currency, rates: j.rates })
    }).catch(() => {})
    return () => { dead = true }
  }, [dateOpen, calKey, calMonth, monthsShown, picking, trip, cur, props.pricesEnabled]) // eslint-disable-line react-hooks/exhaustive-deps
  // round trip, departure picked: cheapest cached return on each day for that departure
  const retKey = calKey && picking === 'return' && range?.from ? `${calKey}|${iso(range.from)}` : ''
  useEffect(() => {
    if (!dateOpen || !retKey || !props.pricesEnabled || !from || !to || !range?.from) return
    let dead = false
    const p = new URLSearchParams({ mode: 'calendar', from: from.code, to: to.code, depart: iso(range.from), trip, cur })
    fetch('/api/flights/prices?' + p.toString()).then(r => r.json()).then((j: CalendarResponse) => {
      if (!dead && j.days) setRetCal({ key: retKey, days: j.days, est: j.est || {}, currency: j.currency, rates: j.rates })
    }).catch(() => {})
    return () => { dead = true }
  }, [dateOpen, retKey]) // eslint-disable-line react-hooks/exhaustive-deps
  const calSrc = picking === 'return' ? retCal : cal
  const fxMap = (m: Record<string, number>): Record<string, number> => {
    if (!props.pricesEnabled) return {}
    const src = calSrc.currency || cur
    if (src === cur || !calSrc.rates) return m
    const out: Record<string, number> = {}
    for (const [k, v] of Object.entries(m)) out[k] = Math.round(displayAmount(v, src, cur, calSrc.rates))
    return out
  }
  const calLabels: Record<string, number> = !props.pricesEnabled ? {} : picking === 'return' ? (retCal.key === retKey ? fxMap(retCal.days) : {}) : (cal.key === calKey ? fxMap(cal.days) : {})
  const calPrices: Record<string, number> = !props.pricesEnabled ? {} : picking === 'return' ? (retCal.key === retKey ? fxMap(retCal.est) : {}) : (cal.key === calKey ? fxMap(cal.est) : {})
  const onDay = (d: Date) => {
    setTouched(true)
    if (trip === 'oneway') { setRange({ from: d, to: undefined }); setDateOpen(false); return }
    if (picking === 'return' && range?.from && !range.to && d > range.from) { setRange({ from: range.from, to: d }); setPicking('depart'); return }
    setRange({ from: d, to: undefined }); setPicking('return')
  }
  const pax = adults + children + infants

  const current = (): FlightQuery | null => {
    if (!from || !to || !range?.from) return null
    return {
      from: from.code, to: to.code, fromCity: !!from.isCity, toCity: !!to.isCity, depart: iso(range.from),
      ret: trip === 'return' && range.to ? iso(range.to) : '',
      adults, children, infants, cabin,
    }
  }
  const travalaHref = (q: FlightQuery) => props.travalaTemplate ? wrapTemplate(props.travalaTemplate, travalaUrl(q)) : travalaUrl(q)
  const runExplore = async (f: Airport, d: Airport) => {
    if (!props.pricesEnabled) { setErr(t('unavailable')); return }
    setErr(''); setQuery(null); setPrices(null); setExplore(null)
    if (typeof window !== 'undefined') window.scrollTo(0, 0)
    setExploreFor({ from: f, region: d.code === '*any' ? '' : (d.code.slice(1) as RegionId) })
    setSearchOpen(false)
    setLoading(true)
    const p = new URLSearchParams({ mode: 'explore', from: f.code, trip, cur })
    if (d.code !== '*any') p.set('region', d.code.slice(1))
    if (touched && range?.from) {
      p.set('depart', iso(range.from))
      if (trip === 'return' && range.to) p.set('return', iso(range.to))
    } else {
      const t0 = today0(); const ms: string[] = []
      for (let i = 0; i < 6; i++) ms.push(ymOf(new Date(t0.getFullYear(), t0.getMonth() + i, 1)))
      p.set('months', ms.join(','))
    }
    try { setExplore(await (await fetch('/api/flights/prices?' + p.toString())).json()) } catch { setExplore({ enabled: true, error: 'unavailable' }) }
    setLoading(false)
  }

  // Keep the page height steady while a search swaps the form/chips for results, so scrollY does not clamp and jump.
  const holdHeight = () => {
    if (typeof document === 'undefined') return
    const el = document.querySelector('[data-bl=flights]') as HTMLElement | null
    if (!el || el.style.position === 'fixed') return
    el.style.minHeight = Math.max(el.offsetHeight, 0) + 'px'
  }
  const releaseHeight = () => {
    if (typeof document === 'undefined') return
    const el = document.querySelector('[data-bl=flights]') as HTMLElement | null
    if (!el) return
    requestAnimationFrame(() => { el.style.minHeight = '' })
  }

  const run = async (override?: { from: Airport; to: Airport; range?: DateRange; seed?: ExploreItem }) => {
    const f = override?.from || from, d = override?.to || to
    const rg = override?.range || range
    if (f && d && isSpecial(d)) { if (f.code !== d.code) await runExplore(f, d); return }
    if (!f || !d || !rg?.from) { setErr(t('sameAirport')); return }
    if (f.code === d.code) { setErr(t('sameAirport')); return }
    setErr(''); setExplore(null); setExploreFor(null); setSearchOpen(false)
    const q: FlightQuery = { from: f.code, to: d.code, fromCity: !!f.isCity, toCity: !!d.isCity, depart: iso(rg.from), ret: trip === 'return' && rg.to ? iso(rg.to) : '', adults, children, infants, cabin }
    if (!validQuery(q)) return
    setQuery(q)
    if (!props.pricesEnabled) {
      window.open(travalaHref(q), '_blank', 'noopener')
      return
    }
    holdHeight()
    setLoading(true); setPrices(null)
    try {
      const p = new URLSearchParams({ from: q.from, to: q.to, depart: q.depart, cur })
      if (q.ret) p.set('return', q.ret)
      const r = await fetch('/api/flights/prices?' + p.toString())
      const data: PricesResponse = await r.json()
      if (override?.seed && data.rows) data.rows = mergeExploreSeed(data.rows, override.seed, f.code, d.code)
      setPrices(data)
    } catch { setPrices({ enabled: true, error: 'unavailable' }) }
    setLoading(false)
    releaseHeight()
  }

  const pickRoute = (a: string, b: string) => {
    const fa = byCode(a), fb = byCode(b)
    if (!fa || !fb) return
    setFrom(fa); setTo(fb)
    if (props.pricesEnabled) run({ from: fa, to: fb })
  }

  const dateFmt = (d?: Date) => d ? new Intl.DateTimeFormat(locale === 'pcm' ? 'en' : locale, { day: 'numeric', month: 'short', weekday: 'short' }).format(d) : ''
  const paxLabel = exploring ? String(pax) : `${pax} ${pax === 1 ? t('passenger') : t('passengers').toLowerCase()}`
  const cabinKeys: Cabin[] = ['economy', 'premium', 'business', 'first']

  return (
    <div
      className={exploring ? 'flights-explore-shell' : 'container mx-auto max-w-5xl px-3 sm:px-4 py-6 sm:py-10'}
      data-bl="flights"
      style={exploring ? { position: 'fixed', left: 0, right: 0, top: mapTop, height: `calc(var(--app-dvh, 100dvh) - ${mapTop}px)`, maxHeight: `calc(var(--app-dvh, 100dvh) - ${mapTop}px)`, zIndex: 30 } : undefined}
    >
      {exploring ? null : (
        <h1 className="text-3xl sm:text-5xl font-semibold tracking-tight text-center mb-6 sm:mb-8 inline-flex items-center justify-center gap-2.5 w-full">{t('flights')}<BetaPill className="text-[11px] px-2 py-0.5 sm:text-xs" /></h1>
      )}

      {exploring ? (
        <div className="flex h-full min-h-0 w-full min-w-0 flex-1" data-bl="explore-layout">
          <aside data-bl="explore-rail" className="hidden sm:flex w-[300px] shrink-0 flex-col bg-background border-r z-20">
            <div className="px-3 pt-3 pb-1 flex items-center gap-2 shrink-0">
              <span className="text-base font-semibold">{t('flights')}</span>
              <BetaPill />
              
            </div>
            <section aria-label={t('flights')} className="px-3 pb-2 shrink-0 explore-rail-form">
        {exploring && searchOpen ? (
          <div className="sm:hidden flex items-center justify-between mb-3">
            <div className="font-semibold">{t('search')}</div>
            <button type="button" data-bl="explore-search-close" onClick={() => setSearchOpen(false)} className="rounded-full border px-3 py-1 text-sm font-medium">{t('close')}</button>
          </div>
        ) : null}
        <div className="explore-row1 flex flex-wrap items-center gap-2 mb-3">
          <select aria-label={t('roundTrip')} value={trip} onChange={e => setTrip(e.target.value as 'return' | 'oneway')} className={selectCls}>
            <option value="return">{t('roundTrip')}</option>
            <option value="oneway">{t('oneWay')}</option>
          </select>
          <Popover>
            <PopoverTrigger asChild>
              <button type="button" className={`${selectCls} inline-flex items-center gap-1.5`}><User className="h-4 w-4" />{paxLabel}</button>
            </PopoverTrigger>
            <PopoverContent align="start" className="w-64">
              <Stepper label={t('adults')} value={adults} min={1} max={9 - children - infants} onChange={n => { setAdults(n); if (infants > n) setInfants(n) }} />
              <Stepper label={t('children')} value={children} min={0} max={9 - adults - infants} onChange={setChildren} />
              <Stepper label={t('infants')} value={infants} min={0} max={Math.min(adults, 9 - adults - children)} onChange={setInfants} />
            </PopoverContent>
          </Popover>
          <select aria-label={t('cabin')} value={cabin} onChange={e => setCabin(e.target.value as Cabin)} className={selectCls}>
            {cabinKeys.map(c => <option key={c} value={c}>{t(c as FKey)}</option>)}
          </select>
          {exploring ? null : (
            <select aria-label={t('currency')} value={cur} onChange={e => setCur(e.target.value)} className={`${selectCls} ml-auto`}>
              {CURRENCIES.map(c => <option key={c} value={c}>{c}</option>)}
            </select>
          )}
        </div>

        <div className={`flex gap-2 ${exploring ? 'flex-col' : 'flex-col lg:flex-row lg:items-stretch'}`}>
          <div className={`flex gap-1.5 flex-1 min-w-0 relative ${exploring ? 'flex-row items-center' : 'flex-col sm:flex-row'}`}>
            <AirportField label={t('from')} icon={<PlaneTakeoff className="h-5 w-5" />} value={from} onPick={setFrom} airports={airports} cityLabel={cityLabel} />
            <button type="button" onClick={swap} aria-label={t('swap')}
              className="self-center -my-1 sm:my-0 sm:-mx-1 z-10 h-9 w-9 shrink-0 rounded-full border bg-background hover:bg-accent flex items-center justify-center rotate-90 sm:rotate-0">
              <ArrowLeftRight className="h-4 w-4" />
            </button>
            <AirportField label={t('to')} icon={<PlaneLanding className="h-5 w-5" />} value={to} onPick={setTo} airports={airports.filter(a => !a.isArea)} extra={anywhereOpts} cityLabel={cityLabel} />
          </div>
          <Popover open={dateOpen} onOpenChange={o => { setDateOpen(o); if (o) { setPicking('depart'); if (range?.from) { const m = new Date(range.from); m.setDate(1); setCalMonth(m) } } }}>
            <PopoverTrigger asChild>
              <button type="button" aria-label={t('dates')}
                className={`flex items-center gap-2 rounded-lg border border-input bg-background px-3 text-left hover:border-foreground ${exploring ? 'h-12 w-full' : 'h-14 lg:w-[19rem]'}`}>
                <CalendarDays className="h-5 w-5 text-muted-foreground shrink-0" />
                <span className="flex-1 min-w-0">
                  <span className="block text-[11px] leading-none text-muted-foreground mb-0.5">{trip === 'return' ? `${t('depart')} – ${t('return')}` : t('depart')}</span>
                  <span className="block text-base font-medium truncate">
                    {dateFmt(range?.from)}{trip === 'return' && range?.to ? ` – ${dateFmt(range.to)}` : ''}
                  </span>
                </span>
              </button>
            </PopoverTrigger>
            <PopoverContent align="end" className="w-auto p-2 max-w-[calc(100vw-1rem)]">
              <FlightsCalendar trip={trip} range={range} onDay={onDay} month={calMonth} onMonth={setCalMonth} months={monthsShown}
                labels={calLabels} prices={calPrices} cur={cur} locale={locale} compact={!wide} disabledBefore={today0()} />
              <div className="flex items-center justify-between gap-3 p-2">
                {props.pricesEnabled ? <span aria-hidden className="inline-flex items-center gap-1"><span className="h-1 w-5 rounded-full bg-emerald-500" /><span className="h-1 w-5 rounded-full bg-zinc-400/60 dark:bg-zinc-500/60" /><span className="h-1 w-5 rounded-full bg-rose-500" /></span> : <span />}
                <button type="button" onClick={() => setDateOpen(false)} className="rounded-full bg-primary text-primary-foreground px-4 py-1.5 text-sm font-semibold">{t('done')}</button>
              </div>
            </PopoverContent>
          </Popover>
        </div>

        <div className={`flex flex-col ${exploring ? 'mt-2' : 'mt-3 items-center gap-2'}`}>
          <button type="button" onClick={() => run()}
            className={`inline-flex items-center justify-center gap-2 rounded-full bg-primary text-primary-foreground hover:bg-primary/90 font-semibold shadow-sm w-full ${exploring ? 'h-9 text-sm' : 'h-12 px-10 text-base sm:w-auto sm:min-w-[14rem]'}`}>
            <Search className="h-5 w-5" />{t('search')}
          </button>
          {err ? <p className="text-sm text-destructive" role="alert">{err}</p> : null}
        </div>
            </section>
            <div id="explore-desktop-rail" data-bl="explore-desktop-rail" className="flex-1 min-h-0 overflow-hidden flex flex-col px-1" />
            <div className="shrink-0 px-3 py-2 border-t flex items-center justify-between gap-2">
              <LanguageSwitcher />
              <select aria-label={t('currency')} value={cur} onChange={e => setCur(e.target.value)} className="h-8 rounded-md border border-input bg-background px-2 text-xs font-medium">
                {CURRENCIES.map(c => <option key={c} value={c}>{c}</option>)}
              </select>
            </div>
          </aside>
          <div className="relative flex-1 min-w-0 h-full" data-bl="explore-map-pane">
            <button type="button" data-bl="explore-summary" onClick={() => setSearchOpen(true)}
              className="sm:hidden absolute z-30 left-3 right-3 top-2 rounded-full border bg-background/95 backdrop-blur-md shadow-md px-3.5 py-2 text-left">
              <span className="block text-sm font-semibold truncate">{from?.city || t('from')} → {to?.city || t('anywhere')}</span>
              <span className="block text-[11px] text-muted-foreground truncate">
                {dateFmt(range?.from)}{trip === 'return' && range?.to ? ` – ${dateFmt(range.to)}` : ''}
              </span>
            </button>
            {searchOpen ? (
              <section data-bl="explore-search-sheet" aria-label={t('flights')} className="sm:hidden absolute inset-0 z-50 bg-background overflow-auto p-3">
        {exploring && searchOpen ? (
          <div className="sm:hidden flex items-center justify-between mb-3">
            <div className="font-semibold">{t('search')}</div>
            <button type="button" data-bl="explore-search-close" onClick={() => setSearchOpen(false)} className="rounded-full border px-3 py-1 text-sm font-medium">{t('close')}</button>
          </div>
        ) : null}
        <div className="explore-row1 flex flex-wrap items-center gap-2 mb-3">
          <select aria-label={t('roundTrip')} value={trip} onChange={e => setTrip(e.target.value as 'return' | 'oneway')} className={selectCls}>
            <option value="return">{t('roundTrip')}</option>
            <option value="oneway">{t('oneWay')}</option>
          </select>
          <Popover>
            <PopoverTrigger asChild>
              <button type="button" className={`${selectCls} inline-flex items-center gap-1.5`}><User className="h-4 w-4" />{paxLabel}</button>
            </PopoverTrigger>
            <PopoverContent align="start" className="w-64">
              <Stepper label={t('adults')} value={adults} min={1} max={9 - children - infants} onChange={n => { setAdults(n); if (infants > n) setInfants(n) }} />
              <Stepper label={t('children')} value={children} min={0} max={9 - adults - infants} onChange={setChildren} />
              <Stepper label={t('infants')} value={infants} min={0} max={Math.min(adults, 9 - adults - children)} onChange={setInfants} />
            </PopoverContent>
          </Popover>
          <select aria-label={t('cabin')} value={cabin} onChange={e => setCabin(e.target.value as Cabin)} className={selectCls}>
            {cabinKeys.map(c => <option key={c} value={c}>{t(c as FKey)}</option>)}
          </select>
          {exploring ? null : (
            <select aria-label={t('currency')} value={cur} onChange={e => setCur(e.target.value)} className={`${selectCls} ml-auto`}>
              {CURRENCIES.map(c => <option key={c} value={c}>{c}</option>)}
            </select>
          )}
        </div>

        <div className={`flex gap-2 ${exploring ? 'flex-col' : 'flex-col lg:flex-row lg:items-stretch'}`}>
          <div className={`flex gap-1.5 flex-1 min-w-0 relative ${exploring ? 'flex-row items-center' : 'flex-col sm:flex-row'}`}>
            <AirportField label={t('from')} icon={<PlaneTakeoff className="h-5 w-5" />} value={from} onPick={setFrom} airports={airports} cityLabel={cityLabel} />
            <button type="button" onClick={swap} aria-label={t('swap')}
              className="self-center -my-1 sm:my-0 sm:-mx-1 z-10 h-9 w-9 shrink-0 rounded-full border bg-background hover:bg-accent flex items-center justify-center rotate-90 sm:rotate-0">
              <ArrowLeftRight className="h-4 w-4" />
            </button>
            <AirportField label={t('to')} icon={<PlaneLanding className="h-5 w-5" />} value={to} onPick={setTo} airports={airports.filter(a => !a.isArea)} extra={anywhereOpts} cityLabel={cityLabel} />
          </div>
          <Popover open={dateOpen} onOpenChange={o => { setDateOpen(o); if (o) { setPicking('depart'); if (range?.from) { const m = new Date(range.from); m.setDate(1); setCalMonth(m) } } }}>
            <PopoverTrigger asChild>
              <button type="button" aria-label={t('dates')}
                className={`flex items-center gap-2 rounded-lg border border-input bg-background px-3 text-left hover:border-foreground ${exploring ? 'h-12 w-full' : 'h-14 lg:w-[19rem]'}`}>
                <CalendarDays className="h-5 w-5 text-muted-foreground shrink-0" />
                <span className="flex-1 min-w-0">
                  <span className="block text-[11px] leading-none text-muted-foreground mb-0.5">{trip === 'return' ? `${t('depart')} – ${t('return')}` : t('depart')}</span>
                  <span className="block text-base font-medium truncate">
                    {dateFmt(range?.from)}{trip === 'return' && range?.to ? ` – ${dateFmt(range.to)}` : ''}
                  </span>
                </span>
              </button>
            </PopoverTrigger>
            <PopoverContent align="end" className="w-auto p-2 max-w-[calc(100vw-1rem)]">
              <FlightsCalendar trip={trip} range={range} onDay={onDay} month={calMonth} onMonth={setCalMonth} months={monthsShown}
                labels={calLabels} prices={calPrices} cur={cur} locale={locale} compact={!wide} disabledBefore={today0()} />
              <div className="flex items-center justify-between gap-3 p-2">
                {props.pricesEnabled ? <span aria-hidden className="inline-flex items-center gap-1"><span className="h-1 w-5 rounded-full bg-emerald-500" /><span className="h-1 w-5 rounded-full bg-zinc-400/60 dark:bg-zinc-500/60" /><span className="h-1 w-5 rounded-full bg-rose-500" /></span> : <span />}
                <button type="button" onClick={() => setDateOpen(false)} className="rounded-full bg-primary text-primary-foreground px-4 py-1.5 text-sm font-semibold">{t('done')}</button>
              </div>
            </PopoverContent>
          </Popover>
        </div>

        <div className={`flex flex-col ${exploring ? 'mt-2' : 'mt-3 items-center gap-2'}`}>
          <button type="button" onClick={() => run()}
            className={`inline-flex items-center justify-center gap-2 rounded-full bg-primary text-primary-foreground hover:bg-primary/90 font-semibold shadow-sm w-full ${exploring ? 'h-9 text-sm' : 'h-12 px-10 text-base sm:w-auto sm:min-w-[14rem]'}`}>
            <Search className="h-5 w-5" />{t('search')}
          </button>
          {err ? <p className="text-sm text-destructive" role="alert">{err}</p> : null}
        </div>
              </section>
            ) : null}
            <ExploreView loading={loading} data={explore} region={exploreFor!.region} t={t} locale={locale} cur={cur} airports={airports} origin={exploreFor!.from} airlines={airlines}
              onSeeFlights={(it, ap) => {
                const dep = fromIso(it.dep), ret = trip === 'return' && it.ret ? fromIso(it.ret) : undefined
                const rg: DateRange = { from: dep, to: ret }
                setRange(rg); setTouched(true); setTo(ap)
                run({ from: exploreFor!.from, to: ap, range: rg, seed: it })
              }} />
          </div>
        </div>
      ) : (
        <>
        <section ref={formRef as any} aria-label={t('flights')} className="rounded-2xl border bg-card text-card-foreground shadow-md p-3 sm:p-5">
        {exploring && searchOpen ? (
          <div className="sm:hidden flex items-center justify-between mb-3">
            <div className="font-semibold">{t('search')}</div>
            <button type="button" data-bl="explore-search-close" onClick={() => setSearchOpen(false)} className="rounded-full border px-3 py-1 text-sm font-medium">{t('close')}</button>
          </div>
        ) : null}
        <div className="explore-row1 flex flex-wrap items-center gap-2 mb-3">
          <select aria-label={t('roundTrip')} value={trip} onChange={e => setTrip(e.target.value as 'return' | 'oneway')} className={selectCls}>
            <option value="return">{t('roundTrip')}</option>
            <option value="oneway">{t('oneWay')}</option>
          </select>
          <Popover>
            <PopoverTrigger asChild>
              <button type="button" className={`${selectCls} inline-flex items-center gap-1.5`}><User className="h-4 w-4" />{paxLabel}</button>
            </PopoverTrigger>
            <PopoverContent align="start" className="w-64">
              <Stepper label={t('adults')} value={adults} min={1} max={9 - children - infants} onChange={n => { setAdults(n); if (infants > n) setInfants(n) }} />
              <Stepper label={t('children')} value={children} min={0} max={9 - adults - infants} onChange={setChildren} />
              <Stepper label={t('infants')} value={infants} min={0} max={Math.min(adults, 9 - adults - children)} onChange={setInfants} />
            </PopoverContent>
          </Popover>
          <select aria-label={t('cabin')} value={cabin} onChange={e => setCabin(e.target.value as Cabin)} className={selectCls}>
            {cabinKeys.map(c => <option key={c} value={c}>{t(c as FKey)}</option>)}
          </select>
          {exploring ? null : (
            <select aria-label={t('currency')} value={cur} onChange={e => setCur(e.target.value)} className={`${selectCls} ml-auto`}>
              {CURRENCIES.map(c => <option key={c} value={c}>{c}</option>)}
            </select>
          )}
        </div>

        <div className={`flex gap-2 ${exploring ? 'flex-col' : 'flex-col lg:flex-row lg:items-stretch'}`}>
          <div className={`flex gap-1.5 flex-1 min-w-0 relative ${exploring ? 'flex-row items-center' : 'flex-col sm:flex-row'}`}>
            <AirportField label={t('from')} icon={<PlaneTakeoff className="h-5 w-5" />} value={from} onPick={setFrom} airports={airports} cityLabel={cityLabel} />
            <button type="button" onClick={swap} aria-label={t('swap')}
              className="self-center -my-1 sm:my-0 sm:-mx-1 z-10 h-9 w-9 shrink-0 rounded-full border bg-background hover:bg-accent flex items-center justify-center rotate-90 sm:rotate-0">
              <ArrowLeftRight className="h-4 w-4" />
            </button>
            <AirportField label={t('to')} icon={<PlaneLanding className="h-5 w-5" />} value={to} onPick={setTo} airports={airports.filter(a => !a.isArea)} extra={anywhereOpts} cityLabel={cityLabel} />
          </div>
          <Popover open={dateOpen} onOpenChange={o => { setDateOpen(o); if (o) { setPicking('depart'); if (range?.from) { const m = new Date(range.from); m.setDate(1); setCalMonth(m) } } }}>
            <PopoverTrigger asChild>
              <button type="button" aria-label={t('dates')}
                className={`flex items-center gap-2 rounded-lg border border-input bg-background px-3 text-left hover:border-foreground ${exploring ? 'h-12 w-full' : 'h-14 lg:w-[19rem]'}`}>
                <CalendarDays className="h-5 w-5 text-muted-foreground shrink-0" />
                <span className="flex-1 min-w-0">
                  <span className="block text-[11px] leading-none text-muted-foreground mb-0.5">{trip === 'return' ? `${t('depart')} – ${t('return')}` : t('depart')}</span>
                  <span className="block text-base font-medium truncate">
                    {dateFmt(range?.from)}{trip === 'return' && range?.to ? ` – ${dateFmt(range.to)}` : ''}
                  </span>
                </span>
              </button>
            </PopoverTrigger>
            <PopoverContent align="end" className="w-auto p-2 max-w-[calc(100vw-1rem)]">
              <FlightsCalendar trip={trip} range={range} onDay={onDay} month={calMonth} onMonth={setCalMonth} months={monthsShown}
                labels={calLabels} prices={calPrices} cur={cur} locale={locale} compact={!wide} disabledBefore={today0()} />
              <div className="flex items-center justify-between gap-3 p-2">
                {props.pricesEnabled ? <span aria-hidden className="inline-flex items-center gap-1"><span className="h-1 w-5 rounded-full bg-emerald-500" /><span className="h-1 w-5 rounded-full bg-zinc-400/60 dark:bg-zinc-500/60" /><span className="h-1 w-5 rounded-full bg-rose-500" /></span> : <span />}
                <button type="button" onClick={() => setDateOpen(false)} className="rounded-full bg-primary text-primary-foreground px-4 py-1.5 text-sm font-semibold">{t('done')}</button>
              </div>
            </PopoverContent>
          </Popover>
        </div>

        <div className={`flex flex-col ${exploring ? 'mt-2' : 'mt-3 items-center gap-2'}`}>
          <button type="button" onClick={() => run()}
            className={`inline-flex items-center justify-center gap-2 rounded-full bg-primary text-primary-foreground hover:bg-primary/90 font-semibold shadow-sm w-full ${exploring ? 'h-9 text-sm' : 'h-12 px-10 text-base sm:w-auto sm:min-w-[14rem]'}`}>
            <Search className="h-5 w-5" />{t('search')}
          </button>
          {err ? <p className="text-sm text-destructive" role="alert">{err}</p> : null}
        </div>
        </section>
        {routes.length > 0 && !query && !exploreFor && (
        <section aria-label={t('popular')} className="mt-6">
          <div className="flex flex-wrap justify-center gap-2">
            {routes.map(([a, b]) => (
              <button key={a + b} type="button" onClick={() => pickRoute(a, b)}
                className="inline-flex items-center justify-center gap-1.5 rounded-full border bg-card px-3.5 py-1.5 text-sm font-medium hover:bg-accent">
                <span>{byCode(a)?.city || a}</span><ArrowRight className="h-3.5 w-3.5 text-muted-foreground" /><span>{byCode(b)?.city || b}</span>
              </button>
            ))}
          </div>
        </section>
        )}
        </>
      )}

      {query && (
        <section className="mt-6 space-y-5">
          {props.pricesEnabled && (
            <Prices loading={loading} data={prices} q={query} t={t} locale={locale} airlines={airlines} cur={cur} travalaTemplate={props.travalaTemplate} travalaPay={props.travalaPay} fromLabel={airports.find(a => a.code === query.from)?.city || query.from} toLabel={airports.find(a => a.code === query.to)?.city || query.to} />
          )}
        </section>
      )}
    </div>
  )
}

function dur(min: number) { return min > 0 ? `${Math.floor(min / 60)} h ${String(min % 60).padStart(2, '0')} m` : '' }

function Prices({ loading, data, q, t, locale, airlines, cur, travalaTemplate, travalaPay, fromLabel, toLabel }: {
  loading: boolean; data: PricesResponse | null; q: FlightQuery; t: (k: FKey, v?: Record<string, string | number>) => string
  locale: string; airlines: Record<string, string>; cur: string; travalaTemplate: string; travalaPay: Pay
  fromLabel?: string; toLabel?: string
}) {
  const loc = locale === 'pcm' ? 'en' : locale
  if (loading) return <p className="text-center text-sm text-muted-foreground" aria-live="polite">{t('loading')}…</p>
  if (!data) return null
  if (data.error) return <p className="text-center text-sm text-muted-foreground">{data.error === 'busy' ? t('busy') : t('unavailable')}</p>
  const rows = data.rows || []
  if (!rows.length) return <p className="text-center text-sm text-muted-foreground">{t('noPrices')}</p>
  const day = (iso8: string) => {
    if (!iso8) return ''
    const d = new Date(iso8.slice(0, 10) + 'T00:00:00')
    return new Intl.DateTimeFormat(loc, { day: 'numeric', month: 'short' }).format(d)
  }
  const hm = (s: string) => s.slice(11, 16)
  return (
    <div>
      <div className="flex items-baseline justify-between gap-3 mb-2 px-1">
        <h2 className="text-lg font-semibold">{data.mode === 'nearby' ? t('nearby') : `${fromLabel || q.from} → ${toLabel || q.to}`}</h2>
        <span className="text-xs text-muted-foreground text-right">{t('approx')} · {t('travalaMay')}</span>
      </div>
      <ul className="rounded-2xl border bg-card divide-y overflow-hidden">
        {rows.map((r: FlightRow, i: number) => {
          const stops = r.transfers === 0 ? t('direct') : r.transfers === 1 ? t('stop') : t('stops', { n: r.transfers })
          const rowQ: FlightQuery = { ...q, depart: r.departAt.slice(0, 10) || q.depart, ret: q.ret ? (r.returnAt.slice(0, 10) || q.ret) : '' }
          const src = data.currency || cur
          const shown = (n: number) => displayAmount(n, src, cur, data.rates)
          const sats = r.e ? (fiatToSats(r.e, src, data.rates || (data.rate ? { [src]: data.rate } : {})) || (data.rate ? Math.round((r.e / data.rate) * 1e8) : 0)) : 0
          const money = (n: number) => formatMoney(shown(n), cur, locale)
          return (
            <li key={i} className="flex flex-col sm:flex-row sm:items-center gap-3 p-4">
              <div className="flex items-center gap-3 flex-1 min-w-0">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src={`https://pics.avs.io/80/80/${encodeURIComponent(r.airline)}.png`} alt="" width={40} height={40} className="h-10 w-10 rounded-md bg-white object-contain shrink-0" loading="lazy" />
                <div className="min-w-0">
                  <div className="font-medium truncate">
                    {day(r.departAt)} {hm(r.departAt)}{r.returnAt ? ` – ${day(r.returnAt)}` : ''}
                  </div>
                  <div className="text-sm text-muted-foreground truncate">
                    {airlines[r.airline] || r.airline}{r.flight ? ` · ${r.airline} ${r.flight}` : ''} · {r.origin} <ArrowRight className="inline h-3 w-3" /> {r.destination}
                  </div>
                  <div className="text-xs text-muted-foreground">
                    {[stops, dur(r.durationTo)].filter(Boolean).join(' · ')}
                  </div>
                </div>
              </div>
              <div className="sm:text-right shrink-0">
                {r.uncertain && r.lo && r.hi ? (
                  <>
                    <div className="text-xl font-bold tabular-nums">{money(r.lo)}–{money(r.hi)}</div>
                    {sats > 0 && <div className="text-xs text-muted-foreground tabular-nums">≈ {sats.toLocaleString(loc)} sats</div>}
                  </>
                ) : r.e ? (
                  <>
                    <div className="text-xl font-bold tabular-nums">{t('about', { p: money(r.e) })}</div>
                    {r.lo && r.hi ? <div className="text-xs text-muted-foreground tabular-nums">{money(r.lo)}–{money(r.hi)}</div> : null}
                    {sats > 0 && <div className="text-xs text-muted-foreground tabular-nums">≈ {sats.toLocaleString(loc)} sats</div>}
                  </>
                ) : i === 0 && rows.length > 1 ? <span className="inline-block rounded-full bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300 px-2.5 py-1 text-xs font-semibold">{t('cheapest')}</span> : null}
              </div>
              <div className="flex flex-col items-stretch sm:items-end gap-1.5 shrink-0">
                <a href={travalaTemplate ? wrapTemplate(travalaTemplate, travalaUrl(rowQ)) : travalaUrl(rowQ)} target="_blank" rel="sponsored noopener"
                  className="rounded-full bg-primary text-primary-foreground px-4 py-2 text-sm font-semibold hover:bg-primary/90 text-center">{t('payBtc')}</a>
                <PayBadges pay={travalaPay} />
              </div>
            </li>
          )
        })}
      </ul>
    </div>
  )
}
