'use client'

import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { BedDouble, CalendarDays, ChevronLeft, ChevronRight, MapPin, Minus, Plus, Search, Star, User, X } from 'lucide-react'
import type { DateRange } from 'react-day-picker'
import { FlightsCalendar } from '@/components/flights-calendar'
import { Popover, PopoverContent, PopoverTrigger } from '@/components/ui/popover'
import { hotelsT, type HKey } from '@/lib/hotels-i18n'
import { FACILITIES, HOTEL_CURRENCIES, MAX_NIGHTS, nightsBetween, travalaHotelUrl, wrapTemplate, type HotelRow, type HotelSearchResponse, type RoomRow } from '@/lib/hotels'
import { convertFiat, fiatToSats } from '@/lib/money'
import { BetaPill } from '@/components/beta-pill'
import { useI18n } from '@/components/i18n-provider'

type City = { name: string; cc: string; region: string; lat: number; lng: number; pop: number; alt: string[]; n: string; nn: string }
type Place = { label: string; q: string; lat?: number; lng?: number }
const GROUPS = 6

const NORM_MAP: Record<string, string> = { 'ø': 'o', 'æ': 'ae', 'œ': 'oe', 'ß': 'ss', 'ł': 'l', 'đ': 'd', 'ı': 'i', 'ð': 'd', 'þ': 'th' }
function norm(s: string): string {
  const t = s.toLowerCase().normalize('NFKD').replace(/\p{M}+/gu, '').replace(/[øæœßłđıðþ]/g, c => NORM_MAP[c] || c)
  return t.replace(/[^\p{L}\p{N} ]+/gu, ' ').replace(/\s+/g, ' ').trim()
}
const iso = (d: Date) => `${d.getFullYear()}-${String(d.getMonth() + 1).padStart(2, '0')}-${String(d.getDate()).padStart(2, '0')}`
const addDays = (d: Date, n: number) => { const x = new Date(d); x.setDate(x.getDate() + n); return x }
const today0 = () => { const d = new Date(); d.setHours(0, 0, 0, 0); return d }

let citiesP: Promise<City[]> | null = null
function loadCities(): Promise<City[]> {
  if (!citiesP) {
    citiesP = fetch('/hotels/cities.json').then(r => r.json()).then((j: { r: string[]; c: Array<[string, string, number, number, number, number, string]> }) =>
      j.c.map(c => ({ name: c[0], cc: c[1], region: j.r[c[2]] || '', lat: c[3], lng: c[4], pop: c[5], alt: c[6] ? c[6].split('|') : [], n: norm(c[0]), nn: '' }))
    ).catch(() => { citiesP = null; return [] })
  }
  return citiesP
}

function rankCities(list: City[], q: string, limit = 8): City[] {
  const s = norm(q)
  if (s.length < 2) return []
  const out: Array<[number, City]> = []
  for (const c of list) {
    let sc = 0
    if (c.n === s) sc = 100
    else if (c.n.startsWith(s)) sc = 80
    else if (c.alt.includes(s)) sc = 90
    else if (c.n.split(' ').some(w => w.startsWith(s))) sc = 55
    else if (c.alt.some(a => a.startsWith(s))) sc = 70
    else if (s.length >= 3 && c.n.includes(s)) sc = 25
    if (!sc) continue
    out.push([sc + Math.log10(c.pop + 1) * 4, c])
  }
  out.sort((a, b) => b[0] - a[0])
  return out.slice(0, limit).map(x => x[1])
}

function countryName(cc: string, locale: string): string {
  try { return new Intl.DisplayNames([locale === 'pcm' ? 'en' : locale], { type: 'region' }).of(cc) || cc } catch { return cc }
}
const cityLabel = (c: City, locale: string) => `${c.name}, ${countryName(c.cc, locale)}`

function Stepper({ label, value, min, max, onChange }: { label: string; value: number; min: number; max: number; onChange: (n: number) => void }) {
  return (
    <div className="flex items-center justify-between py-2 gap-3">
      <span className="text-sm font-medium">{label}</span>
      <div className="flex items-center gap-3">
        <button type="button" aria-label={`− ${label}`} disabled={value <= min} onClick={() => onChange(value - 1)} className="h-8 w-8 rounded-full border flex items-center justify-center disabled:opacity-30 hover:bg-accent"><Minus className="h-4 w-4" /></button>
        <span className="w-4 text-center text-sm tabular-nums">{value}</span>
        <button type="button" aria-label={`+ ${label}`} disabled={value >= max} onClick={() => onChange(value + 1)} className="h-8 w-8 rounded-full border flex items-center justify-center disabled:opacity-30 hover:bg-accent"><Plus className="h-4 w-4" /></button>
      </div>
    </div>
  )
}

const selectCls = 'h-9 rounded-full border border-input bg-background px-3 text-sm font-medium outline-none hover:bg-accent focus:ring-1 focus:ring-foreground cursor-pointer'

function PlaceField({ label, placeholder, value, onPick, cities, locale, searchFor }: {
  label: string; placeholder: string; value: Place | null; onPick: (p: Place) => void; cities: City[]; locale: string; searchFor: (q: string) => string
}) {
  const [text, setText] = useState('')
  const [open, setOpen] = useState(false)
  const [hi, setHi] = useState(0)
  const [focused, setFocused] = useState(false)
  const shown = focused ? text : value?.label || ''
  const options = useMemo<Array<{ key: string; label: string; sub?: string; place: Place }>>(() => {
    if (!open) return []
    const res = rankCities(cities, text).map(c => ({
      key: `${c.name}|${c.cc}|${c.lat}`, label: cityLabel(c, locale), sub: c.region && c.region !== c.name ? c.region : undefined,
      place: { label: cityLabel(c, locale), q: c.name, lat: c.lat, lng: c.lng } as Place,
    }))
    const t = text.trim()
    if (t.length >= 2) res.push({ key: 'free', label: searchFor(t), sub: undefined, place: { label: t, q: t } })
    return res
  }, [open, cities, text, locale, searchFor])
  const choose = (o: { place: Place }) => { onPick(o.place); setOpen(false); setText(''); setFocused(false); (document.activeElement as HTMLElement | null)?.blur?.() }
  return (
    <div className="relative flex-1 min-w-0">
      <div className="flex items-center gap-2 rounded-lg border border-input bg-background px-3 h-14 focus-within:border-foreground focus-within:ring-1 focus-within:ring-foreground">
        <span className="text-muted-foreground shrink-0"><MapPin className="h-5 w-5" /></span>
        <div className="flex-1 min-w-0">
          <label className="block text-[11px] leading-none text-muted-foreground mb-0.5">{label}</label>
          <input
            value={shown} placeholder={placeholder}
            autoComplete="off" autoCorrect="off" spellCheck={false} role="combobox" aria-expanded={open} aria-label={label}
            onFocus={e => { setFocused(true); setText(''); setOpen(true); setHi(0); e.currentTarget.select() }}
            onBlur={() => { setFocused(false); setOpen(false) }}
            onChange={e => { setText(e.target.value); setOpen(true); setHi(0) }}
            onKeyDown={e => {
              if (e.key === 'ArrowDown') { e.preventDefault(); setHi(h => Math.min(h + 1, options.length - 1)) }
              else if (e.key === 'ArrowUp') { e.preventDefault(); setHi(h => Math.max(h - 1, 0)) }
              else if (e.key === 'Enter' && options[hi]) { e.preventDefault(); choose(options[hi]) }
              else if (e.key === 'Escape') { setOpen(false) }
            }}
            className="w-full bg-transparent outline-none text-base font-medium truncate"
          />
        </div>
      </div>
      {open && options.length > 0 && (
        <ul role="listbox" className="absolute z-40 left-0 right-0 mt-1 max-h-80 overflow-auto rounded-lg border bg-popover text-popover-foreground shadow-lg">
          {options.map((o, i) => (
            <li key={o.key} role="option" aria-selected={i === hi} onMouseDown={e => { e.preventDefault(); choose(o) }} onMouseEnter={() => setHi(i)}
              className={`flex items-center gap-3 px-3 py-2.5 cursor-pointer ${i === hi ? 'bg-accent' : ''}`}>
              {o.key === 'free' ? <Search className="h-4 w-4 text-muted-foreground shrink-0" /> : <MapPin className="h-4 w-4 text-muted-foreground shrink-0" />}
              <span className="min-w-0 flex-1">
                <span className="block text-sm font-medium truncate">{o.label}</span>
                {o.sub ? <span className="block text-xs text-muted-foreground truncate">{o.sub}</span> : null}
              </span>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

function Stars({ n }: { n: number }) {
  if (n <= 0) return null
  return (
    <span className="inline-flex items-center gap-px text-amber-500" aria-label={`${n}`}>
      {Array.from({ length: Math.round(n) }, (_, i) => <Star key={i} className="h-3.5 w-3.5 fill-current" />)}
    </span>
  )
}

function money(n: number, cur: string, locale: string): string {
  const loc = locale === 'pcm' ? 'en' : locale
  try { return new Intl.NumberFormat(loc, { style: 'currency', currency: cur, maximumFractionDigits: n >= 100 ? 0 : 2 }).format(n).replace(/\u00a0/g, ' ') } catch { return `${Math.round(n)} ${cur}` }
}
const bigImg = (u: string) => u.replace(/_b\.jpg$/, '_y.jpg')

type Sort = 'price' | 'rating' | 'stars'

export function HotelsSearch(props: { travalaTemplate: string; defaultCurrency: string; locale: string; travalaPay?: Array<'lightning' | 'onchain'> }) {
  const { locale } = props
  const { t: ui } = useI18n()
  const t = useMemo(() => hotelsT(locale), [locale])
  const [cities, setCities] = useState<City[]>([])
  const [cur, setCur] = useState(props.defaultCurrency)
  const [place, setPlace] = useState<Place | null>(null)
  const [range, setRange] = useState<DateRange | undefined>(() => ({ from: addDays(today0(), 21), to: addDays(today0(), 24) }))
  const [dateOpen, setDateOpen] = useState(false)
  const [calMonth, setCalMonth] = useState<Date>(() => { const d = today0(); d.setDate(1); return d })
  const [wide, setWide] = useState(true)
  const [adults, setAdults] = useState(2)
  const [kids, setKids] = useState<number[]>([])
  const [rooms, setRooms] = useState(1)
  const [err, setErr] = useState('')
  const [loading, setLoading] = useState(false)
  const [done, setDone] = useState(0)
  const [failed, setFailed] = useState(false)
  const [busyMsg, setBusyMsg] = useState(false)
  const [hotels, setHotels] = useState<HotelRow[]>([])
  const [rates, setRates] = useState<Record<string, number> | null>(null)
  const [shown, setShown] = useState<{ nights: number; label: string; ci: string; co: string; rooms: string[]; q: string; lat?: number; lng?: number } | null>(null)
  const [facSel, setFacSel] = useState<string[]>([])
  const [open, setOpen] = useState<HotelRow | null>(null)
  const resultsRef = useRef<HTMLElement | null>(null)
  const [sort, setSort] = useState<Sort>('price')
  const [minStars, setMinStars] = useState(0)
  const [freeOnly, setFreeOnly] = useState(false)
  const runId = useRef(0)

  useEffect(() => { loadCities().then(setCities) }, [])
  useEffect(() => {
    const mq = window.matchMedia('(min-width: 768px)')
    const f = () => setWide(mq.matches)
    f(); mq.addEventListener('change', f)
    return () => mq.removeEventListener('change', f)
  }, [])

  const dateFmt = (d?: Date) => d ? new Intl.DateTimeFormat(locale === 'pcm' ? 'en' : locale, { day: 'numeric', month: 'short' }).format(d) : ''
  const nightsSel = range?.from && range.to ? nightsBetween(iso(range.from), iso(range.to)) : 0
  const guestsTotal = (adults + kids.length) * rooms
  const guestLabel = `${t('guestN', { n: guestsTotal })}${rooms > 1 ? ' · ' + t('roomN', { n: rooms }) : ''}`
  const searchForFn = useCallback((q: string) => t('searchFor', { q }), [t])

  const onDay = (d: Date) => {
    if (!range?.from || range.to || d <= range.from) { setRange({ from: d, to: undefined }); return }
    if (nightsBetween(iso(range.from), iso(d)) > MAX_NIGHTS) { setRange({ from: d, to: undefined }); return }
    setRange({ from: range.from, to: d }); setDateOpen(false)
  }

  const run = useCallback(async (pl: Place | null = place) => {
    setErr('')
    if (!pl) { setErr(t('pickPlace')); return }
    if (!range?.from || !range.to) { setErr(t('pickDates')); setDateOpen(true); return }
    const ci = iso(range.from), co = iso(range.to)
    const n = nightsBetween(ci, co)
    if (n < 1 || n > MAX_NIGHTS) { setErr(t('pickDates')); return }
    const id = ++runId.current
    const occ = [String(adults), ...kids.map(String)].join(',')
    const roomsParam = Array.from({ length: rooms }, () => occ).join(';')
    setLoading(true); setFailed(false); setHotels([]); setDone(0); setOpen(null); setShown({ nights: n, label: pl.label, ci, co, rooms: roomsParam.split(';'), q: pl.q, lat: pl.lat, lng: pl.lng })
    let scrolled = false
    const seen = new Map<string, HotelRow>()
    let ok = 0, bad = 0, busy = false
    await Promise.all(Array.from({ length: GROUPS }, async (_, g) => {
      const p = new URLSearchParams({ q: pl.q, in: ci, out: co, rooms: roomsParam, g: String(g) })
      if (pl.lat != null && pl.lng != null) { p.set('lat', String(pl.lat)); p.set('lng', String(pl.lng)) }
      await new Promise(r => setTimeout(r, g * 350)) // stagger so the six slices do not hit the rate limit together
      let got = false, busyWait = 0
      for (let attempt = 0; attempt < 4 && !got; attempt++) {
        if (attempt) await new Promise(r => setTimeout(r, busyWait || 2500 * attempt))
        if (id !== runId.current) return
        try {
          const r = await fetch('/api/hotels/search?' + p.toString())
          const j: HotelSearchResponse = await r.json()
          if (r.status === 429) { busy = true; busyWait = Math.min(10000, Math.max(2500, (Number((j as { retryAfter?: number }).retryAfter) || 3) * 1000)) }
          if (id !== runId.current) return
          if (j.ok) {
            if (j.rates) setRates(j.rates)
            for (const h of j.hotels) seen.set(h.id, h)
            setHotels(Array.from(seen.values()))
            if (!scrolled) { scrolled = true; requestAnimationFrame(() => resultsRef.current?.scrollIntoView({ block: 'start', behavior: 'smooth' })) }
            if (!j.partial) got = true
            else if (attempt >= 2) got = true
            ok++
          }
        } catch { /* retried below */ }
      }
      if (!got) bad++
      if (id === runId.current) setDone(d => d + 1)
    }))
    if (id !== runId.current) return
    setLoading(false)
    if (!ok && bad) { setFailed(true); setBusyMsg(busy) }
  }, [place, range, adults, kids, rooms, t])

  const pickPopular = (name: string) => {
    const c = cities.find(x => x.name === name)
    if (!c) return
    const pl = { label: cityLabel(c, locale), q: c.name, lat: c.lat, lng: c.lng }
    setPlace(pl); run(pl)
  }

  const list = useMemo(() => {
    let l = hotels.filter(h => h.stars >= minStars && (!freeOnly || h.freeCancel) && facSel.every(f => h.fac.includes(f)))
    l = [...l].sort((a, b) =>
      sort === 'price' ? a.usdNight - b.usdNight
      : sort === 'rating' ? (b.rating ?? 0) - (a.rating ?? 0) || a.usdNight - b.usdNight
      : b.stars - a.stars || a.usdNight - b.usdNight)
    return l
  }, [hotels, sort, minStars, freeOnly, facSel])
  const facCount = useMemo(() => { const m: Record<string, number> = {}; for (const h of hotels) for (const f of h.fac) m[f] = (m[f] || 0) + 1; return m }, [hotels])

  const openHotel = (h: HotelRow) => { setOpen(h); try { window.history.pushState({ hotel: h.id }, '', '#hotel-' + h.id) } catch { /* ignore */ } }
  const closeHotel = () => { setOpen(null); if (window.location.hash.startsWith('#hotel-')) window.history.back() }
  useEffect(() => {
    const onPop = () => { if (!window.location.hash.startsWith('#hotel-')) setOpen(null) }
    const onKey = (e: KeyboardEvent) => { if (e.key !== 'Escape') return; if (window.location.hash.startsWith('#hotel-')) window.history.back(); else setOpen(null) }
    window.addEventListener('popstate', onPop); window.addEventListener('keydown', onKey)
    return () => { window.removeEventListener('popstate', onPop); window.removeEventListener('keydown', onKey) }
  }, [])

  const priced = (usd: number) => {
    const local = cur === 'USD' ? usd : convertFiat(usd, 'USD', cur, rates)
    return local
  }

  return (
    <div className="container mx-auto max-w-6xl px-3 sm:px-4 py-6 sm:py-10" data-bl="hotels">
      <h1 className="text-3xl sm:text-5xl font-semibold tracking-tight text-center mb-6 sm:mb-8 inline-flex items-center justify-center gap-2.5 w-full">{t('hotels')}<BetaPill className="text-[11px] px-2 py-0.5 sm:text-xs" /></h1>

      <section aria-label={t('hotels')} className="rounded-2xl border bg-card text-card-foreground shadow-md p-3 sm:p-5 max-w-5xl mx-auto">
        <div className="flex flex-col lg:flex-row gap-2 lg:items-stretch">
          <PlaceField label={t('where')} placeholder={t('where')} value={place} onPick={setPlace} cities={cities} locale={locale} searchFor={searchForFn} />
          <Popover open={dateOpen} onOpenChange={o => { setDateOpen(o); if (o && range?.from) { const m = new Date(range.from); m.setDate(1); setCalMonth(m) } }}>
            <PopoverTrigger asChild>
              <button type="button" aria-label={t('dates')} className="flex items-center gap-2 rounded-lg border border-input bg-background px-3 h-14 text-left lg:w-[17rem] hover:border-foreground">
                <CalendarDays className="h-5 w-5 text-muted-foreground shrink-0" />
                <span className="flex-1 min-w-0">
                  <span className="block text-[11px] leading-none text-muted-foreground mb-0.5">{t('checkIn')} – {t('checkOut')}</span>
                  <span className="block text-base font-medium truncate">{dateFmt(range?.from)}{range?.to ? ` – ${dateFmt(range.to)}` : ''}</span>
                </span>
              </button>
            </PopoverTrigger>
            <PopoverContent align="end" className="w-auto p-2 max-w-[calc(100vw-1rem)]">
              <FlightsCalendar trip="return" range={range} onDay={onDay} month={calMonth} onMonth={setCalMonth} months={wide ? 2 : 1}
                labels={{}} cur={cur} locale={locale} compact={!wide} disabledBefore={today0()} />
              <div className="flex items-center justify-between gap-3 p-2">
                <span className="text-sm text-muted-foreground">{nightsSel > 0 ? (nightsSel === 1 ? t('night') : t('nights', { n: nightsSel })) : ''}</span>
                <button type="button" onClick={() => setDateOpen(false)} className="rounded-full bg-primary text-primary-foreground px-4 py-1.5 text-sm font-semibold">{t('done')}</button>
              </div>
            </PopoverContent>
          </Popover>
          <Popover>
            <PopoverTrigger asChild>
              <button type="button" aria-label={t('guests')} className="flex items-center gap-2 rounded-lg border border-input bg-background px-3 h-14 text-left lg:w-[13rem] hover:border-foreground">
                <User className="h-5 w-5 text-muted-foreground shrink-0" />
                <span className="flex-1 min-w-0">
                  <span className="block text-[11px] leading-none text-muted-foreground mb-0.5">{t('guests')}</span>
                  <span className="block text-base font-medium truncate">{guestLabel}</span>
                </span>
              </button>
            </PopoverTrigger>
            <PopoverContent align="end" className="w-72">
              <Stepper label={t('adults')} value={adults} min={1} max={6} onChange={setAdults} />
              <Stepper label={t('children')} value={kids.length} min={0} max={4} onChange={n => setKids(k => n > k.length ? [...k, 8] : k.slice(0, n))} />
              {kids.map((a, i) => (
                <div key={i} className="flex items-center justify-between py-1 gap-3">
                  <span className="text-sm text-muted-foreground">{t('age')} · {i + 1}</span>
                  <select aria-label={`${t('age')} ${i + 1}`} value={a} onChange={e => setKids(k => k.map((x, j) => j === i ? Number(e.target.value) : x))} className={selectCls}>
                    {Array.from({ length: 18 }, (_, v) => <option key={v} value={v}>{v}</option>)}
                  </select>
                </div>
              ))}
              <Stepper label={t('rooms')} value={rooms} min={1} max={4} onChange={setRooms} />
            </PopoverContent>
          </Popover>
          <select aria-label={t('currency')} value={cur} onChange={e => setCur(e.target.value)} className="h-14 rounded-lg border border-input bg-background px-3 text-base font-medium outline-none hover:border-foreground focus:ring-1 focus:ring-foreground cursor-pointer">
            {HOTEL_CURRENCIES.map(c => <option key={c} value={c}>{c}</option>)}
          </select>
        </div>
        <div className="mt-3 flex flex-col items-center gap-2">
          <button type="button" onClick={() => run()} className="inline-flex items-center justify-center gap-2 rounded-full bg-primary text-primary-foreground hover:bg-primary/90 h-12 px-10 text-base font-semibold shadow-sm w-full sm:w-auto sm:min-w-[14rem]">
            <Search className="h-5 w-5" />{t('search')}
          </button>
          {err ? <p className="text-sm text-destructive" role="alert">{err}</p> : null}
        </div>
      </section>

      {!shown && cities.length > 0 && (
        <section aria-label={t('popular')} className="mt-6">
          <div className="flex flex-wrap justify-center gap-2">
            {['Stockholm', 'London', 'Paris', 'New York City', 'Dubai', 'Bangkok', 'Lisbon', 'Barcelona', 'Tokyo', 'Asunción'].map(n => {
              const c = cities.find(x => x.name === n)
              return c ? (
                <button key={n} type="button" onClick={() => pickPopular(n)} className="inline-flex items-center gap-1.5 rounded-full border bg-card px-3.5 py-1.5 text-sm font-medium hover:bg-accent">
                  <MapPin className="h-3.5 w-3.5 text-muted-foreground" />{c.name === 'New York City' ? 'New York' : c.name}
                </button>
              ) : null
            })}
          </div>
        </section>
      )}

      {shown && (
        <section ref={resultsRef} style={{ overflowAnchor: 'none', scrollMarginTop: 72 }} className="mt-6" aria-live="polite">
          <div className="flex flex-wrap items-center gap-2 mb-4">
            <p className="text-sm font-medium mr-auto truncate">
              {shown.label}{!loading || hotels.length ? <span className="text-muted-foreground"> · {t('results', { n: list.length })}</span> : null}
            </p>
            <select aria-label={t('starsFilter')} value={minStars} onChange={e => setMinStars(Number(e.target.value))} className={selectCls}>
              <option value={0}>{t('starsFilter')}</option>
              {[3, 4, 5].map(s => <option key={s} value={s}>{s}★+</option>)}
            </select>
            {hotels.length > 0 && (
              <Popover>
                <PopoverTrigger asChild><button type="button" className={`${selectCls} ${facSel.length ? 'bg-foreground text-background hover:bg-foreground' : ''}`}>{t('amenities')}{facSel.length ? ` · ${facSel.length}` : ''}</button></PopoverTrigger>
                <PopoverContent align="end" className="w-64">
                  {FACILITIES.filter(([k]) => facCount[k]).map(([k, label]) => (
                    <label key={k} className="flex items-center gap-2 py-1.5 text-sm cursor-pointer">
                      <input type="checkbox" checked={facSel.includes(k)} onChange={() => setFacSel(v => v.includes(k) ? v.filter(x => x !== k) : [...v, k])} className="h-4 w-4" />
                      <span className="flex-1">{label}</span><span className="text-xs text-muted-foreground tabular-nums">{facCount[k]}</span>
                    </label>
                  ))}
                </PopoverContent>
              </Popover>
            )}
            <button type="button" aria-pressed={freeOnly} onClick={() => setFreeOnly(v => !v)} className={`${selectCls} ${freeOnly ? 'bg-foreground text-background hover:bg-foreground' : ''}`}>{t('freeCancel')}</button>
            <select aria-label={t('sortLabel')} value={sort} onChange={e => setSort(e.target.value as Sort)} className={selectCls}>
              <option value="price">{t('sortPrice')}</option>
              <option value="rating">{t('sortRating')}</option>
              <option value="stars">{t('sortStars')}</option>
            </select>
          </div>

          {failed && <p className="text-center text-muted-foreground py-12">{busyMsg ? t('busy') : t('unavailable')}</p>}
          {!failed && !loading && list.length === 0 && <p className="text-center text-muted-foreground py-12">{t('noHotels')}</p>}

          <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {list.map(h => {
              const night = priced(h.usdNight), total = priced(h.usdTotal)
              const sats = rates ? fiatToSats(h.usdTotal, 'USD', rates) : null
              const usd = cur !== 'USD' ? h.usdTotal : null
              const hu = travalaHotelUrl(h.name, h.id, { checkIn: shown.ci, checkOut: shown.co, rooms: shown.rooms })
              const href = props.travalaTemplate ? wrapTemplate(props.travalaTemplate, hu) : hu
              return (
                <li key={h.id} onPointerEnter={() => { loadRooms(h, shown) }} onTouchStart={() => { loadRooms(h, shown) }} className="rounded-2xl border bg-card text-card-foreground overflow-hidden flex flex-col shadow-sm">
                  <button type="button" onClick={() => openHotel(h)} className="block w-full aspect-[4/3] bg-muted relative text-left" aria-label={h.name}>
                    {h.img ? <img src={bigImg(h.img)} onError={e => { const i = e.currentTarget; if (i.src !== h.img) i.src = h.img }} alt="" loading="lazy" referrerPolicy="no-referrer" className="absolute inset-0 h-full w-full object-cover" /> : <span className="absolute inset-0 flex items-center justify-center text-muted-foreground"><BedDouble className="h-10 w-10" /></span>}
                  </button>
                  <div className="p-4 flex flex-col gap-2 flex-1">
                    <div className="flex items-start gap-2">
                      <h2 className="text-base font-semibold leading-snug line-clamp-2 flex-1"><button type="button" onClick={() => openHotel(h)} className="text-left hover:underline">{h.name}</button></h2>
                      {h.rating != null && <span className="shrink-0 rounded-md bg-primary text-primary-foreground px-1.5 py-0.5 text-sm font-semibold tabular-nums">{h.rating.toFixed(1)}</span>}
                    </div>
                    <div className="flex items-center gap-2 text-xs text-muted-foreground flex-wrap">
                      <Stars n={h.stars} />
                      {h.reviews > 0 && <span>{h.reviews.toLocaleString(locale === 'pcm' ? 'en' : locale)} {t('reviews')}</span>}
                    </div>
                    {(h.address || h.headline) && <p className="text-xs text-muted-foreground line-clamp-1">{[h.headline, h.address].filter(Boolean).join(' · ')}</p>}
                    {h.freeCancel && <p className="text-xs text-emerald-600 dark:text-emerald-400 font-medium">{t('freeCancel')}</p>}
                    <div className="mt-auto pt-2">
                      {night != null && total != null ? (
                        <>
                          <p className="text-xl font-semibold tabular-nums">{money(night, cur, locale)} <span className="text-sm font-normal text-muted-foreground">/ {t('perNight')}</span></p>
                          <p className="text-sm text-muted-foreground tabular-nums">{money(total, cur, locale)} · {t('nightsTotal', { n: shown.nights === 1 ? t('night') : t('nights', { n: shown.nights }) })}</p>
                          {(sats != null || usd != null) && (
                            <p className="text-xs text-muted-foreground tabular-nums">
                              {sats != null ? `≈ ${sats.toLocaleString('en-US')} sats` : ''}{sats != null && usd != null ? ' · ' : ''}{usd != null ? `≈ ${money(usd, 'USD', 'en')}` : ''}
                            </p>
                          )}
                        </>
                      ) : null}
                      <a href={href} target="_blank" rel="sponsored noopener" className="mt-3 inline-flex w-full items-center justify-center rounded-full bg-primary text-primary-foreground px-4 py-2 text-sm font-semibold hover:bg-primary/90">{t('payBtc')}</a>
                      {props.travalaPay && props.travalaPay.length > 0 && (
                        <span className="mt-1.5 flex justify-center gap-1">
                          {props.travalaPay.includes('lightning') && <span className="rounded-full bg-[#F5B000] text-[#111] px-2 py-0.5 text-[10px] font-semibold">{ui('lightning')}</span>}
                          {props.travalaPay.includes('onchain') && <span className="rounded-full bg-[#1E3A8A] text-white px-2 py-0.5 text-[10px] font-semibold">{ui('onchain')}</span>}
                        </span>
                      )}
                    </div>
                  </div>
                </li>
              )
            })}
            {loading && list.length < 6 && Array.from({ length: 6 - list.length }, (_, i) => (
              <li key={'sk' + i} aria-hidden className="rounded-2xl border bg-card overflow-hidden animate-pulse">
                <div className="aspect-[4/3] bg-muted" /><div className="p-4 space-y-3"><div className="h-4 w-3/4 bg-muted rounded" /><div className="h-3 w-1/2 bg-muted rounded" /><div className="h-6 w-1/3 bg-muted rounded" /></div>
              </li>
            ))}
          </ul>
        </section>
      )}
      {open && shown && <HotelDetail h={open} shown={shown} cur={cur} rates={rates} locale={locale} t={t} template={props.travalaTemplate} onClose={closeHotel} />}
    </div>
  )
}

const roomsCache = new Map<string, Promise<RoomRow[]>>()
function roomsKey(h: HotelRow, sh: { ci: string; co: string; rooms: string[] }) { return [h.id, sh.ci, sh.co, sh.rooms.join(';')].join('|') }
function loadRooms(h: HotelRow, sh: { q: string; ci: string; co: string; rooms: string[]; lat?: number; lng?: number }): Promise<RoomRow[]> {
  const k = roomsKey(h, sh)
  let p = roomsCache.get(k)
  if (!p) {
    const q = new URLSearchParams({ id: h.id, q: sh.q, in: sh.ci, out: sh.co, rooms: sh.rooms.join(';') })
    if (sh.lat != null && sh.lng != null) { q.set('lat', String(sh.lat)); q.set('lng', String(sh.lng)) }
    p = fetch('/api/hotels/rooms?' + q.toString()).then(r => r.json()).then(j => (j.ok ? j.rooms : []) as RoomRow[]).catch(() => [] as RoomRow[])
    p.then(r => { if (!r.length) roomsCache.delete(k) })
    roomsCache.set(k, p)
    if (roomsCache.size > 60) roomsCache.delete(roomsCache.keys().next().value as string)
  }
  return p
}

function Gallery({ imgs, name, loading }: { imgs: string[]; name: string; loading?: boolean }) {
  const { t: ui } = useI18n()
  const ref = useRef<HTMLDivElement | null>(null)
  const [idx, setIdx] = useState(0)
  const [full, setFull] = useState<number | null>(null)
  const n = imgs.length
  const step = () => { const el = ref.current; const c = el?.children[1] as HTMLElement | undefined; return el && c ? c.offsetLeft - (el.children[0] as HTMLElement).offsetLeft : el?.clientWidth || 1 }
  const onScroll = () => { const el = ref.current; if (el) setIdx(Math.max(0, Math.min(n - 1, Math.round(el.scrollLeft / step())))) }
  const go = (d: number) => { const el = ref.current; if (el) el.scrollTo({ left: Math.max(0, Math.min(n - 1, idx + d)) * step(), behavior: 'smooth' }) }
  useEffect(() => {
    if (full == null) return
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') { e.stopImmediatePropagation(); setFull(null) }
      else if (e.key === 'ArrowRight') setFull(i => (i == null ? i : Math.min(n - 1, i + 1)))
      else if (e.key === 'ArrowLeft') setFull(i => (i == null ? i : Math.max(0, i - 1)))
    }
    window.addEventListener('keydown', onKey, true)
    return () => window.removeEventListener('keydown', onKey, true)
  }, [full, n])
  if (!n) return <div className="w-full aspect-[4/3] bg-muted" />
  return (
    <div className="relative bg-muted group">
      <div ref={ref} onScroll={onScroll} className="flex gap-1.5 sm:gap-0 overflow-x-auto snap-x snap-mandatory [scrollbar-width:none] [&::-webkit-scrollbar]:hidden" style={{ WebkitOverflowScrolling: 'touch' }}>
        {imgs.map((u, i) => (
          <button key={u} type="button" onClick={() => setFull(i)} aria-label={`${name} ${i + 1} / ${n}`} className="snap-center shrink-0 w-[92%] sm:w-full first:ml-0 block">
            <img src={u} alt="" loading={i < 2 ? 'eager' : 'lazy'} referrerPolicy="no-referrer" className="w-full aspect-[4/3] object-cover" />
          </button>
        ))}
      </div>
      {n <= 1 && loading && <span className="absolute left-3 top-3 rounded-full bg-black/60 text-white px-2.5 py-1 text-xs font-semibold tabular-nums pointer-events-none animate-pulse">1 / …</span>}
      {n > 1 && <span className="absolute left-3 top-3 rounded-full bg-black/60 text-white px-2.5 py-1 text-xs font-semibold tabular-nums pointer-events-none">{idx + 1} / {n}</span>}
      {n > 1 && (
        <div className="absolute inset-x-0 bottom-3 pointer-events-none flex justify-center"><div className="flex items-center gap-1.5 rounded-full bg-black/60 px-2.5 py-1.5">
          {imgs.slice(0, 14).map((u, i) => <span key={u} className={`h-1.5 rounded-full transition-all ${i === idx ? "w-5 bg-white" : "w-1.5 bg-white/60"}`} />)}
        </div></div>
      )}
      {n > 1 && idx > 0 && <button type="button" onClick={() => go(-1)} aria-label={ui('a11yPrevPhoto')} className="hidden sm:flex absolute left-3 top-1/2 -translate-y-1/2 h-10 w-10 items-center justify-center rounded-full bg-background/90 border shadow hover:bg-background"><ChevronLeft className="h-5 w-5" /></button>}
      {n > 1 && idx < n - 1 && <button type="button" onClick={() => go(1)} aria-label={ui('a11yNextPhoto')} className="hidden sm:flex absolute right-3 top-1/2 -translate-y-1/2 h-10 w-10 items-center justify-center rounded-full bg-background/90 border shadow hover:bg-background"><ChevronRight className="h-5 w-5" /></button>}
      {full != null && (
        <div className="fixed inset-0 z-[60] bg-black flex items-center justify-center" role="dialog" aria-label={name} onClick={() => setFull(null)}>
          <img src={imgs[full]} alt="" referrerPolicy="no-referrer" className="max-h-full max-w-full object-contain" />
          <span className="absolute left-3 top-3 rounded-full bg-white/15 text-white px-2.5 py-1 text-xs font-semibold tabular-nums">{full + 1} / {n}</span>
          <button type="button" aria-label={ui('close')} onClick={e => { e.stopPropagation(); setFull(null) }} className="absolute right-3 top-3 h-10 w-10 rounded-full bg-white/15 text-white flex items-center justify-center"><X className="h-5 w-5" /></button>
          {full > 0 && <button type="button" aria-label={ui('a11yPrevPhoto')} onClick={e => { e.stopPropagation(); setFull(full - 1) }} className="absolute left-3 top-1/2 -translate-y-1/2 h-11 w-11 rounded-full bg-white/15 text-white flex items-center justify-center"><ChevronLeft className="h-6 w-6" /></button>}
          {full < n - 1 && <button type="button" aria-label={ui('a11yNextPhoto')} onClick={e => { e.stopPropagation(); setFull(full + 1) }} className="absolute right-3 top-1/2 -translate-y-1/2 h-11 w-11 rounded-full bg-white/15 text-white flex items-center justify-center"><ChevronRight className="h-6 w-6" /></button>}
        </div>
      )}
    </div>
  )
}

function HotelDetail({ h, shown, cur, rates, locale, t, template, onClose }: {
  h: HotelRow; shown: { nights: number; ci: string; co: string; rooms: string[]; q: string; lat?: number; lng?: number }; cur: string; rates: Record<string, number> | null
  locale: string; t: (k: HKey, v?: Record<string, string | number>) => string; template: string; onClose: () => void
}) {
  const { t: ui } = useI18n()
  const [rooms, setRooms] = useState<RoomRow[] | null>(null)
  useEffect(() => {
    let dead = false
    loadRooms(h, shown).then(r => { if (!dead) setRooms(r) })
    const prev = document.body.style.overflow; document.body.style.overflow = 'hidden'
    return () => { dead = true; document.body.style.overflow = prev }
  }, [h.id, shown])
  const gallery = useMemo(() => { const m = new Map<string, string>(); const add = (u: string) => { const k = u.replace(/_[a-z]\.jpg$/, ''); if (!m.has(k)) m.set(k, u) }; if (h.img) add(h.img.replace(/_b\.jpg$/, '_z.jpg')); for (const r of rooms || []) for (const u of r.imgs) add(u); return Array.from(m.values()).slice(0, 14) }, [h.img, rooms])
  const hu = travalaHotelUrl(h.name, h.id, { checkIn: shown.ci, checkOut: shown.co, rooms: shown.rooms })
  const href = template ? wrapTemplate(template, hu) : hu
  const conv = (usd: number) => cur === 'USD' ? usd : convertFiat(usd, 'USD', cur, rates)
  const night = conv(h.usdNight), total = conv(h.usdTotal)
  const sats = rates ? fiatToSats(h.usdTotal, 'USD', rates) : null
  const label = (id: string) => FACILITIES.find(f => f[0] === id)?.[1] || id.toLowerCase().replace(/_/g, ' ').replace(/^./, c => c.toUpperCase())
  return (
    <div className="fixed inset-0 z-50 flex justify-end" role="dialog" aria-modal="true" aria-label={h.name}>
      <div className="absolute inset-0 bg-black/50" onClick={onClose} />
      <div className="relative w-full sm:max-w-xl bg-background text-foreground h-full overflow-y-auto shadow-2xl">
        <button type="button" onClick={onClose} aria-label={ui('close')} className="absolute right-3 top-3 z-10 h-9 w-9 rounded-full bg-background/90 border flex items-center justify-center hover:bg-accent"><X className="h-5 w-5" /></button>
        <Gallery imgs={gallery} name={h.name} loading={rooms === null} />
        <div className="p-5 space-y-4">
          <div className="flex items-start gap-3">
            <div className="flex-1 min-w-0">
              <h2 className="text-xl font-semibold leading-snug">{h.name}</h2>
              <div className="mt-1 flex items-center gap-2 text-sm text-muted-foreground flex-wrap"><Stars n={h.stars} />{h.reviews > 0 && <span>{h.reviews.toLocaleString(locale === 'pcm' ? 'en' : locale)} {t('reviews')}</span>}</div>
              {(h.address || h.headline) && <p className="mt-1 text-sm text-muted-foreground">{[h.address, h.headline].filter(Boolean).join(' · ')}</p>}
            </div>
            {h.rating != null && <span className="shrink-0 rounded-md bg-primary text-primary-foreground px-2 py-1 text-base font-semibold tabular-nums">{h.rating.toFixed(1)}</span>}
          </div>
          {night != null && total != null && (
            <div>
              <p className="text-2xl font-semibold tabular-nums">{money(night, cur, locale)} <span className="text-sm font-normal text-muted-foreground">/ {t('perNight')}</span></p>
              <p className="text-sm text-muted-foreground tabular-nums">{money(total, cur, locale)} · {t('nightsTotal', { n: shown.nights === 1 ? t('night') : t('nights', { n: shown.nights }) })}{sats != null ? ` · ≈ ${sats.toLocaleString('en-US')} sats` : ''}</p>
            </div>
          )}
          <a href={href} target="_blank" rel="sponsored noopener" className="inline-flex w-full items-center justify-center rounded-full bg-primary text-primary-foreground px-4 py-3 text-base font-semibold hover:bg-primary/90">{t('payBtc')}</a>
          {h.desc && <p className="text-sm leading-relaxed">{h.desc}</p>}
          {h.fac.length > 0 && (
            <ul className="flex flex-wrap gap-1.5">{h.fac.map(f => <li key={f} className="rounded-full border px-2.5 py-1 text-xs">{label(f)}</li>)}</ul>
          )}
          {rooms === null && <div className="space-y-2 animate-pulse">{[0, 1, 2].map(i => <div key={i} className="h-14 rounded-lg bg-muted" />)}</div>}
          {rooms && rooms.length > 0 && (
            <ul className="divide-y rounded-xl border">
              {rooms.map(r => {
                const rn = conv(r.usdNight), rt = conv(r.usdTotal)
                return (
                  <li key={r.id} className="flex items-center gap-3 p-3">
                    <div className="flex-1 min-w-0">
                      <p className="text-sm font-medium truncate">{r.name || t('rooms')}</p>
                      <p className="text-xs text-muted-foreground">{[r.meal, r.refundable === true ? t('freeCancel') : ''].filter(Boolean).join(' · ')}</p>
                      {r.amenities.length > 0 && <p className="text-xs text-muted-foreground truncate">{r.amenities.slice(0, 4).join(' · ')}</p>}
                    </div>
                    {rn != null && rt != null && <div className="text-right tabular-nums"><p className="text-sm font-semibold">{money(rn, cur, locale)}</p><p className="text-xs text-muted-foreground">{money(rt, cur, locale)}</p></div>}
                  </li>
                )
              })}
            </ul>
          )}
        </div>
      </div>
    </div>
  )
}
