import { NextRequest, NextResponse } from 'next/server'
import { busyResponse, clientIp, overLimit } from '@/lib/public-limit'
import { fetchPriceRates } from '@/lib/price-rates'
import { estimate } from '@/lib/flights-price'
import { isTravalaBookable } from '@/lib/flights-travala-carriers'
import { originsOf } from '@/lib/flights-areas'
import { destCanon, destCodes } from '@/lib/flights-dest-alts'
import type { PriceRates } from '@/lib/price-rates'
import { CURRENCIES, DATE_RE, IATA_RE, MONTH_RE, REGIONS, type CalendarResponse, type ExploreItem, type ExploreResponse, type FlightRow, type PricesResponse, type RegionId } from '@/lib/flights'
import hubs from '@/data/flights_explore_hubs.json'

export const dynamic = 'force-dynamic'

const API = 'https://api.travelpayouts.com/aviasales/v3/prices_for_dates'
const GROUPED = 'https://api.travelpayouts.com/aviasales/v3/grouped_prices'

function foundAt(link: string): string {
  // The API's own link carries search_date=DDMMYYYY: the day this fare was seen in an Aviasales search.
  const m = /[?&]search_date=(\d{2})(\d{2})(\d{4})/.exec(link || '')
  return m ? `${m[3]}-${m[2]}-${m[1]}` : ''
}

/** Search/calendar: drop cache older than 48 h (Aviasales cache is built from the last ~48 h of searches). Explore uses a looser window so region maps can fill major dests. */
const MAX_AGE_MS = 48 * 3600 * 1000
const EXPLORE_MAX_AGE_MS = 14 * 24 * 3600 * 1000
function fresh(found: string, maxAgeMs = MAX_AGE_MS, allowMissing = false): boolean {
  if (!found) return allowMissing
  const cutoff = new Date(Date.now() - maxAgeMs).toISOString().slice(0, 10)
  return found.slice(0, 10) >= cutoff
}
function exploreFresh(found: string): boolean { return fresh(found, EXPLORE_MAX_AGE_MS, true) }


async function query(token: string, p: Record<string, string>, endpoint = API): Promise<any> {
  const url = endpoint + '?' + new URLSearchParams(p).toString()
  const r = await fetch(url, { headers: { 'X-Access-Token': token, Accept: 'application/json' }, next: { revalidate: 300 } })
  if (!r.ok) throw new Error('upstream ' + r.status)
  const j = await r.json()
  if (!j || j.success === false) throw new Error('upstream error')
  return j.data ?? []
}

function mapRow(d: any): FlightRow | null {
  const price = Number(d?.price)
  if (!Number.isFinite(price) || price <= 0 || typeof d?.link !== 'string') return null
  return {
    airline: String(d.airline || '').toUpperCase().slice(0, 6), flight: String(d.flight_number || ''),
    origin: String(d.origin_airport || d.origin || ''), destination: String(d.destination_airport || d.destination || ''),
    price, departAt: String(d.departure_at || ''), returnAt: String(d.return_at || ''),
    transfers: Number(d.transfers) || 0, returnTransfers: Number(d.return_transfers) || 0,
    durationTo: Number(d.duration_to ?? d.duration) || 0, durationBack: Number(d.duration_back) || 0,
    foundAt: foundAt(d.link), link: d.link,
  }
}


function fxPayload(rates: PriceRates | null, cur: string) {
  if (!rates) return { currency: cur }
  const map: Record<string, number> = { ...rates.rates, USD: rates.usd }
  const rate = cur === 'USD' ? rates.usd : map[cur]
  return { currency: cur, rate: rate || undefined, usdRate: rates.usd || undefined, rates: map, ratesAt: rates.fetchedAt }
}

export async function GET(req: NextRequest) {
  // public: per-IP limit on cache misses (identical requests are served from the CDN)
  const wait = overLimit('flights', clientIp(req), 40, 60_000)
  if (wait) return busyResponse(wait)
  const token = (process.env.TRAVELPAYOUTS_TOKEN || '').trim()
  if (!token) return NextResponse.json<PricesResponse>({ enabled: false })
  const sp = req.nextUrl.searchParams
  const from = (sp.get('from') || '').toUpperCase(), to = (sp.get('to') || '').toUpperCase()
  const depart = sp.get('depart') || '', ret = sp.get('return') || ''
  let cur = (sp.get('cur') || 'USD').toUpperCase()
  if (!(CURRENCIES as readonly string[]).includes(cur)) cur = 'USD'
  if (sp.get('mode') === 'calendar') return calendar(token, sp, from, to, cur)
  if (sp.get('mode') === 'explore') return explore(token, sp, from, cur)
  const froms = originsOf(from)
  if (!froms.length || !IATA_RE.test(to) || froms.includes(to) || !DATE_RE.test(depart) || (ret && !DATE_RE.test(ret))) {
    return NextResponse.json<PricesResponse>({ enabled: true, error: 'bad request' }, { status: 400 })
  }
  try {
    let rows: FlightRow[] = []
    let mode: 'exact' | 'nearby' = 'exact'
    const keep = (r: FlightRow | null): r is FlightRow => !!r && fresh(r.foundAt) && isTravalaBookable(r.airline)
    const tos = destCodes(to)
    const pull = async (origin: string, exact: boolean) => {
      const parts = await Promise.all(tos.map(async dest => {
        const base: Record<string, string> = { origin, destination: dest, currency: cur.toLowerCase(), sorting: 'price', one_way: ret ? 'false' : 'true', market: 'us' }
        try {
          const raw = await query(token, { ...base, departure_at: exact ? depart : depart.slice(0, 7), ...(ret ? { return_at: exact ? ret : ret.slice(0, 7) } : {}), limit: exact ? '40' : '60' })
          return (raw as any[]).map(mapRow).filter(keep)
        } catch { return [] as FlightRow[] }
      }))
      return parts.flat()
    }
    rows = (await inBatches(froms, 4, o => pull(o, true))).flat()
    if (!rows.length) {
      rows = (await inBatches(froms, 4, o => pull(o, false))).flat()
      mode = 'nearby'
    }
    if (!rows.length) {
      // last resort: cheap / month-matrix cache (same sources as Explore fill), never invent prices
      rows = (await inBatches(froms, 4, o => fillSearch(token, o, to, cur, ret))).flat().filter(keep)
      if (rows.length) mode = 'nearby'
    }
    const rates = await fetchPriceRates()
    const rate = rates ? (cur === 'USD' ? rates.usd : rates.rates[cur]) : 0
    const usdRate = rates?.usd || 0
    rows = rows.slice(0, 10).map(r => {
      const e = estimate(r.price, r.airline, r.origin || froms[0] || from, r.destination || to, cur, rate, usdRate, { depart: r.departAt, found: r.foundAt })
      return e ? { ...r, ...e } : r
    })
    const body: PricesResponse = { enabled: true, ...fxPayload(rates, cur), mode, rows }
    return NextResponse.json(body, { headers: { 'Cache-Control': 'public, max-age=60, s-maxage=300, stale-while-revalidate=600', 'X-Robots-Tag': 'noindex' } })
  } catch {
    return NextResponse.json<PricesResponse>({ enabled: true, error: 'unavailable' }, { status: 502 })
  }
}

/** Calendar prices: cheapest cached fare per day (never interpolated; days with no cached fare are simply absent).
 *  oneway: one-way fares per departure day. return: round-trip totals per departure day, or, when `depart` is given,
 *  the cheapest round-trip total per return day for that departure. Cached 15 min upstream, private 5 min here. */
async function calendar(token: string, sp: URLSearchParams, from: string, to: string, cur: string) {
  const trip = sp.get('trip') === 'oneway' ? 'oneway' : 'return'
  const months = (sp.get('months') || '').split(',').filter(Boolean).slice(0, 2)
  const depart = sp.get('depart') || ''
  const froms = originsOf(from)
  const bad = !froms.length || !IATA_RE.test(to) || froms.includes(to) || (depart ? !DATE_RE.test(depart) : !months.length || months.some(m => !MONTH_RE.test(m)))
  if (bad) return NextResponse.json<CalendarResponse>({ enabled: true, error: 'bad request' }, { status: 400 })
  try {
    const baseOf = (origin: string): Record<string, string> => ({ origin, destination: to, currency: cur.toLowerCase(), market: 'us' })
    const days: Record<string, number> = {}
    const meta: Record<string, { airline: string; durationTo: number; duration: number; found: string; dep: string }> = {}
    const take = (d: string, p: number, r: any) => {
      if (!(DATE_RE.test(d) && Number.isFinite(p) && p > 0)) return
      const al = String(r?.airline || '').toUpperCase()
      if (!isTravalaBookable(al)) return
      if (days[d] !== undefined && p >= days[d]) return
      days[d] = p
      meta[d] = { airline: al, durationTo: Number(r?.duration_to ?? r?.duration) || 0, duration: Number(r?.duration) || 0, found: foundAt(String(r?.link || '')), dep: String(r?.departure_at || depart || d).slice(0, 10) }
    }
    if (depart) {
      const parts = await inBatches(froms, 4, o => query(token, { ...baseOf(o), departure_at: depart, one_way: 'false', sorting: 'price', limit: '1000' }) as Promise<any[]>)
      for (const rows of parts) {
        for (const r of rows || []) {
          if (!fresh(foundAt(String(r?.link || '')))) continue
          take(String(r?.return_at || '').slice(0, 10), Number(r?.price), r)
        }
      }
    } else {
      const jobs: Array<Promise<any>> = []
      for (const o of froms) for (const m of months) jobs.push(query(token, { ...baseOf(o), departure_at: m, group_by: 'departure_at', one_way: trip === 'oneway' ? 'true' : 'false' }, GROUPED))
      const parts = await Promise.all(jobs)
      for (const g of parts) {
        for (const [d, r] of Object.entries((g || {}) as Record<string, any>)) {
          if (!fresh(foundAt(String(r?.link || '')))) continue
          take(d, Number(r?.price), r)
        }
      }
    }
    const rates = await fetchPriceRates()
    const rate = rates ? (cur === 'USD' ? rates.usd : rates.rates[cur]) : 0
    const usdRate = rates?.usd || 0
    const est: Record<string, number> = {}
    for (const [d, p] of Object.entries(days)) {
      const m = meta[d]
      const e = estimate(p, m?.airline || '', froms[0] || from, to, cur, rate, usdRate, { depart: m?.dep || depart || d, found: m?.found })
      if (e) est[d] = e.e
    }
    return NextResponse.json<CalendarResponse>({ enabled: true, ...fxPayload(rates, cur), kind: depart ? 'return' : 'depart', days, est: Object.keys(est).length ? est : undefined }, { headers: { 'Cache-Control': 'public, max-age=60, s-maxage=300, stale-while-revalidate=600', 'X-Robots-Tag': 'noindex' } })
  } catch {
    return NextResponse.json<CalendarResponse>({ enabled: true, error: 'unavailable' }, { status: 502 })
  }
}



async function fillSearch(token: string, origin: string, dest: string, cur: string, ret: string): Promise<FlightRow[]> {
  const dests = destCodes(dest)
  const month = (ret || '').slice(0, 7) || new Date().toISOString().slice(0, 7)
  const out: FlightRow[] = []
  const push = (r: any, origin0: string, dest0: string) => {
    const row = mapRow({
      ...r,
      origin: r?.origin || r?.origin_airport || origin0,
      destination: r?.destination_airport || r?.destination || dest0,
      airline: r?.airline,
      flight_number: r?.flight_number || r?.flight,
      price: r?.price ?? r?.value,
      departure_at: r?.departure_at || r?.depart_date,
      return_at: r?.return_at || r?.return_date,
      transfers: r?.transfers ?? r?.number_of_changes,
      duration_to: r?.duration_to ?? r?.duration,
      link: r?.link || '',
    })
    if (row) out.push(row)
  }
  for (const d of dests) {
    const [cheap, matrix, dated] = await Promise.all([
      softQuery(token, CHEAP, { origin, destination: d, currency: cur.toLowerCase() }),
      softQuery(token, MONTH_MATRIX, { origin, destination: d, currency: cur.toLowerCase(), show_to_affiliates: 'true' }),
      softQuery(token, API, { origin, destination: d, currency: cur.toLowerCase(), departure_at: month, one_way: ret ? 'false' : 'true', sorting: 'price', limit: '40', market: 'us' }),
    ])
    const cheapRoot = cheap && typeof cheap === 'object' && !Array.isArray(cheap) ? cheap as Record<string, any> : {}
    for (const monthsMap of Object.values(cheapRoot)) {
      if (!monthsMap || typeof monthsMap !== 'object') continue
      for (const rec of Object.values(monthsMap as Record<string, any>)) {
        if (rec && typeof rec === 'object') push(rec, origin, d)
      }
    }
    for (const r of Array.isArray(matrix) ? matrix : []) push(r, origin, d)
    for (const r of Array.isArray(dated) ? dated : []) push(r, origin, d)
  }
  // if this is a return search, keep rows that have a return date
  return ret ? out.filter(r => !!(r.returnAt || '').slice(0, 10)) : out
}

const CHEAP = 'https://api.travelpayouts.com/v1/prices/cheap'
const MONTH_MATRIX = 'https://api.travelpayouts.com/v2/prices/month-matrix'
const LATEST = 'https://api.travelpayouts.com/v2/prices/latest'
const DIRECTIONS = 'https://api.travelpayouts.com/v1/city-directions'
const HUBS = hubs as Record<string, string[]>

async function softQuery(token: string, endpoint: string, p: Record<string, string>): Promise<any> {
  const url = endpoint + '?' + new URLSearchParams(p).toString()
  try {
    const r = await fetch(url, { headers: { 'X-Access-Token': token, Accept: 'application/json' }, next: { revalidate: 300 } })
    if (!r.ok) return null
    const j = await r.json()
    if (!j || j.success === false) return null
    return j.data ?? j
  } catch {
    return null
  }
}

async function inBatches<T, R>(items: T[], size: number, fn: (x: T) => Promise<R>): Promise<R[]> {
  const out: R[] = []
  for (let i = 0; i < items.length; i += size) {
    out.push(...await Promise.all(items.slice(i, i + size).map(fn)))
  }
  return out
}

/** "Anywhere" / region search: cheapest cached fare from the origin to each destination city.
 *  Unique monthly cache plus city-directions/latest, then per-hub cheap + month-matrix fill so major
 *  destinations in every region still get a bubble when any recent data exists. Explore freshness is 14 days
 *  (search/calendar stay at 48 h). Regions can be requested via `region`; the browser also filters.
 *  The client plots every returned dest; a short list is filtered to the visible map area. */
async function explore(token: string, sp: URLSearchParams, from: string, cur: string) {
  const trip = sp.get('trip') === 'oneway' ? 'oneway' : 'return'
  const depart = sp.get('depart') || '', ret = sp.get('return') || ''
  const months = (sp.get('months') || '').split(',').filter(Boolean).slice(0, 6)
  const region = (REGIONS as readonly string[]).includes(sp.get('region') || '') ? (sp.get('region') as RegionId) : ''
  const froms = originsOf(from)
  const bad = !froms.length || (depart ? !DATE_RE.test(depart) : !months.length || months.some(m => !MONTH_RE.test(m))) || (ret && !DATE_RE.test(ret))
  if (bad) return NextResponse.json<ExploreResponse>({ enabled: true, error: 'bad request' }, { status: 400 })
  try {
    const best = new Map<string, ExploreItem>()
    /** Airlines seen for a dest/airport, used to fill unique-cache rows that omit the carrier (otherwise LCC fares are estimated as full-service and map pins undercut the option list). */
    const airlineHint = new Map<string, string>()
    const take = (it: Partial<ExploreItem> & { d?: string; a?: string; p?: number }) => {
      const d = destCanon(String(it.d || '')), a = String(it.a || it.d || d)
      const p = Number(it.p)
      if (!Number.isFinite(p) || p <= 0 || !IATA_RE.test(d) || !IATA_RE.test(a)) return
      if (froms.includes(a) || froms.includes(d)) return
      if (!exploreFresh(it.f || '')) return
      if (trip === 'return' && !(it.ret || '').slice(0, 10)) return
      const al = (it.airline || '').toUpperCase()
      if (al && !isTravalaBookable(al)) return
      if (al) {
        if (!airlineHint.has(d)) airlineHint.set(d, al)
        if (a !== d && !airlineHint.has(a)) airlineHint.set(a, al)
      }
      const cur0 = best.get(d)
      if (cur0 && cur0.p <= p) {
        // only attach a carrier to a cheaper row when the fares are close; otherwise a
        // later SAS row would mis-label a cheaper Ryanair cache fare (STO–Tenerife).
        if (al && !cur0.airline && isTravalaBookable(al) && p <= cur0.p * 1.10) cur0.airline = al
        return
      }
      const hinted = (!al && (airlineHint.get(d) || airlineHint.get(a))) || ''
      const useHint = hinted && isTravalaBookable(hinted)
      best.set(d, {
        d, a, p,
        dep: (it.dep || '').slice(0, 10),
        ret: (it.ret || '').slice(0, 10),
        f: (it.f || '').slice(0, 10),
        n: Number(it.n) || 0,
        dur: Number(it.dur) || 0,
        airline: al || (useHint ? hinted : ''),
      })
    }

    const baseOf = (origin: string): Record<string, string> => ({ origin, currency: cur.toLowerCase(), market: 'us', unique: 'true', sorting: 'price', limit: '1000', one_way: trip === 'oneway' ? 'true' : 'false' })
    const monthCalls = depart
      ? [{ departure_at: depart, ...(trip === 'return' && ret ? { return_at: ret } : {}) }]
      : months.map(m => ({ departure_at: m }))
    const [parts, directionsList, latestList] = await Promise.all([
      inBatches(froms, 3, origin => Promise.all(monthCalls.map(c => query(token, { ...baseOf(origin), ...c }).catch(() => []) as Promise<any[]>))),
      inBatches(froms, 3, origin => softQuery(token, DIRECTIONS, { origin, currency: cur.toLowerCase() })),
      inBatches(froms, 3, origin => softQuery(token, LATEST, { origin, currency: cur.toLowerCase(), period_type: 'year', page: '1', limit: '1000', show_to_affiliates: 'true' })),
    ])
    for (const originParts of parts) {
    for (const rows of originParts) {
      for (const r of rows || []) {
        take({
          d: String(r?.destination || ''), a: String(r?.destination_airport || r?.destination || ''),
          p: Number(r?.price), dep: String(r?.departure_at || ''), ret: String(r?.return_at || ''),
          f: foundAt(String(r?.link || '')), n: Number(r?.transfers) || 0,
          dur: Number(r?.duration_to ?? r?.duration) || 0, airline: String(r?.airline || ''),
        })
      }
    }
    }
    for (const directions of directionsList) {
    const dirData = directions && typeof directions === 'object' && !Array.isArray(directions) ? directions : {}
    for (const [code, v] of Object.entries(dirData as Record<string, any>)) {
      if (!v || typeof v !== 'object') continue
      take({
        d: String(v.destination || code), a: String(v.destination_airport || v.destination || code),
        p: Number(v.price ?? v.value), dep: String(v.depart_date || v.departure_at || ''),
        ret: String(v.return_date || v.return_at || ''), f: String(v.found_at || '').slice(0, 10),
        n: Number(v.number_of_changes ?? v.transfers) || 0, dur: Number(v.duration) || 0,
        airline: String(v.airline || ''),
      })
    }
    }
    for (const latest of latestList) {
    for (const r of Array.isArray(latest) ? latest : []) {
      take({
        d: String(r?.destination || ''), a: String(r?.destination_airport || r?.destination || ''),
        p: Number(r?.value ?? r?.price), dep: String(r?.depart_date || r?.departure_at || ''),
        ret: String(r?.return_date || r?.return_at || ''), f: String(r?.found_at || '').slice(0, 10),
        n: Number(r?.number_of_changes ?? r?.transfers) || 0, dur: Number(r?.duration) || 0,
        airline: String(r?.airline || ''),
      })
    }
    }

    // Anywhere used to take the first 48 missing hubs from a Europe-first flatten, so Asia and
    // South America rarely got a fill. Fill up to 8 missing hubs in every region (40 when one region is requested).
    const wantedByRegion: Array<[string, string[]]> = region ? [[region, HUBS[region] || []]] : Object.entries(HUBS)
    const missing: string[] = []
    const seenMiss = new Set<string>()
    for (const [, list] of wantedByRegion) {
      const cap = region ? 40 : 8
      let n = 0
      for (const c of list) {
        if (!IATA_RE.test(c) || froms.includes(c)) continue
        const d = destCanon(c)
        if (best.has(d) || seenMiss.has(d)) continue
        seenMiss.add(d)
        missing.push(c)
        n++
        if (n >= cap) break
      }
    }
    await inBatches(missing, 16, async (dest) => {
      const [cheap, matrix] = await Promise.all([
        softQuery(token, CHEAP, { origin: froms[0], destination: dest, currency: cur.toLowerCase() }),
        softQuery(token, MONTH_MATRIX, { origin: froms[0], destination: dest, currency: cur.toLowerCase(), show_to_affiliates: 'true' }),
      ])
      const cheapRoot = cheap && typeof cheap === 'object' && !Array.isArray(cheap) ? cheap as Record<string, any> : {}
      for (const [city, monthsMap] of Object.entries(cheapRoot)) {
        if (!monthsMap || typeof monthsMap !== 'object') continue
        for (const rec of Object.values(monthsMap as Record<string, any>)) {
          if (!rec || typeof rec !== 'object') continue
          take({
            d: String(rec.destination || city || dest), a: String(rec.destination_airport || rec.destination || city || dest),
            p: Number(rec.price ?? rec.value), dep: String(rec.departure_at || rec.depart_date || ''),
            ret: String(rec.return_at || rec.return_date || ''), f: String(rec.found_at || rec.expires || '').slice(0, 10),
            n: Number(rec.number_of_changes ?? rec.transfers) || 0, dur: Number(rec.duration) || 0,
            airline: String(rec.airline || ''),
          })
        }
      }
      for (const r of Array.isArray(matrix) ? matrix : []) {
        take({
          d: String(r?.destination || dest), a: String(r?.destination_airport || r?.destination || dest),
          p: Number(r?.value ?? r?.price), dep: String(r?.depart_date || r?.departure_at || ''),
          ret: String(r?.return_date || r?.return_at || ''), f: String(r?.found_at || '').slice(0, 10),
          n: Number(r?.number_of_changes ?? r?.transfers) || 0, dur: Number(r?.duration) || 0,
          airline: String(r?.airline || ''),
        })
      }
      return 0
    })

    for (const it of best.values()) {
      if (!it.airline) {
        const h = airlineHint.get(it.d) || airlineHint.get(it.a) || ''
        if (h && isTravalaBookable(h)) it.airline = h
      }
    }
    const items = Array.from(best.values()).filter(it => isTravalaBookable(it.airline)).sort((x, y) => x.p - y.p).slice(0, 1500)
    const rates = await fetchPriceRates()
    const rate = rates ? (cur === 'USD' ? rates.usd : rates.rates[cur]) : 0
    const usdRate = rates?.usd || 0
    const priced = items.map(it => {
      const e = estimate(it.p, it.airline || '', froms[0] || from, it.a || it.d, cur, rate, usdRate, { depart: it.dep, found: it.f })
      return e ? { ...it, ...e } : it
    })
    return NextResponse.json<ExploreResponse>({ enabled: true, ...fxPayload(rates, cur), items: priced }, { headers: { 'Cache-Control': 'public, max-age=60, s-maxage=300, stale-while-revalidate=600', 'X-Robots-Tag': 'noindex' } })
  } catch {
    return NextResponse.json<ExploreResponse>({ enabled: true, error: 'unavailable' }, { status: 502 })
  }
}
