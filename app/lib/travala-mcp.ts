/** Server-only client for the Travala Travel MCP (https://travel-mcp.travala.com/mcp, streamable HTTP).
 *  Only the read-only search tool is ever called. No book / cancel / wallet / payment tool is wired in here.
 *  The OAuth grant is scope mcp:read (view only). Tokens live in one DB row (table travala_mcp_state) or, for local
 *  development, in the file named by TRAVALA_STATE_FILE. Nothing here is ever logged or returned to the browser. */
import { prisma } from '@/lib/db'
import { promises as fs } from 'fs'
import type { HotelRow } from '@/lib/hotels'

const MCP_URL = 'https://travel-mcp.travala.com/mcp'
const TOKEN_URL = 'https://travel-mcp.travala.com/oauth/token'
const UA = 'BitcoinListings/1.0 (+https://bitcoinlistings.org)'
const KEY = 'oauth'

export type TravalaState = { client_id: string; client_secret: string; access_token: string; refresh_token: string; expires_at: number }

export class TravalaAuthError extends Error {}

// ---- token storage -------------------------------------------------------------------------------------
let ensured: Promise<void> | null = null
function ensureTable(): Promise<void> {
  if (!ensured) {
    ensured = prisma.$executeRawUnsafe(`CREATE TABLE IF NOT EXISTS travala_mcp_state (k TEXT PRIMARY KEY, v TEXT NOT NULL, updated_at TIMESTAMPTZ(6) NOT NULL DEFAULT now())`)
      .then(() => undefined).catch(e => { ensured = null; throw e })
  }
  return ensured
}
const useFile = () => !!process.env.TRAVALA_STATE_FILE

async function readFileState(): Promise<TravalaState | null> {
  try { return JSON.parse(await fs.readFile(process.env.TRAVALA_STATE_FILE as string, 'utf8')) } catch { return null }
}

/** Replace the stored grant (used by the box to seed or re-seed a fresh authorisation). */
export async function saveState(s: TravalaState): Promise<void> {
  g.__travala = undefined
  if (useFile()) { await fs.writeFile(process.env.TRAVALA_STATE_FILE as string, JSON.stringify(s), { mode: 0o600 }); return }
  await ensureTable()
  await prisma.$executeRawUnsafe(
    `INSERT INTO travala_mcp_state (k, v, updated_at) VALUES ($1, $2, now()) ON CONFLICT (k) DO UPDATE SET v = EXCLUDED.v, updated_at = now()`, KEY, JSON.stringify(s))
}

async function refresh(s: TravalaState): Promise<TravalaState> {
  const body = new URLSearchParams({ grant_type: 'refresh_token', refresh_token: s.refresh_token, client_id: s.client_id, client_secret: s.client_secret })
  const r = await fetch(TOKEN_URL, { method: 'POST', headers: { 'User-Agent': UA, 'Content-Type': 'application/x-www-form-urlencoded' }, body, cache: 'no-store' })
  const j: any = await r.json().catch(() => ({}))
  if (!r.ok || !j.access_token) {
    if (r.status === 400 || r.status === 401) throw new TravalaAuthError('refresh rejected')
    throw new Error('token endpoint ' + r.status)
  }
  return { ...s, access_token: j.access_token, refresh_token: j.refresh_token || s.refresh_token, expires_at: Date.now() + (Number(j.expires_in) || 3600) * 1000 }
}

type G = { __travala?: { token: string; exp: number } }
const g = globalThis as unknown as G
const SKEW = 90_000

/** A valid access token. Refresh tokens rotate, so the refresh happens inside one DB transaction that holds the row lock. */
export async function accessToken(force = false): Promise<string> {
  const c = g.__travala
  if (!force && c && c.exp - SKEW > Date.now()) return c.token
  let st: TravalaState
  if (useFile()) {
    const cur = await readFileState()
    if (!cur) throw new TravalaAuthError('no state')
    st = cur
    if (force || st.expires_at - SKEW <= Date.now()) { st = await refresh(st); await saveState(st) }
  } else {
    await ensureTable()
    st = await prisma.$transaction(async tx => {
      const rows = await tx.$queryRawUnsafe<Array<{ v: string }>>(`SELECT v FROM travala_mcp_state WHERE k = $1 FOR UPDATE`, KEY)
      if (!rows.length) throw new TravalaAuthError('no state')
      let cur: TravalaState = JSON.parse(rows[0].v)
      if (force && c && cur.access_token === c.token || cur.expires_at - SKEW <= Date.now()) {
        cur = await refresh(cur)
        await tx.$executeRawUnsafe(`UPDATE travala_mcp_state SET v = $2, updated_at = now() WHERE k = $1`, KEY, JSON.stringify(cur))
      }
      return cur
    }, { timeout: 25000, maxWait: 10000 })
  }
  g.__travala = { token: st.access_token, exp: st.expires_at }
  return st.access_token
}

// ---- MCP call ------------------------------------------------------------------------------------------
const sleep = (ms: number) => new Promise(res => setTimeout(res, ms))

// at most 3 MCP calls in flight per server instance (Travala allows 60 requests a minute per token)
let inflight = 0
const waiters: Array<() => void> = []
async function slot<T>(f: () => Promise<T>): Promise<T> {
  while (inflight >= 3) await new Promise<void>(r => waiters.push(r))
  inflight++
  try { return await f() } finally { inflight--; waiters.shift()?.() }
}

async function mcpCall(name: string, args: Record<string, unknown>, tries = 5, reauth = true): Promise<any> {
  if (name !== 'travala_search_hotel' && name !== 'travala_search_package') throw new Error('tool not allowed') // read-only search tools only
  const token = await accessToken()
  const r = await slot(() => fetch(MCP_URL, {
    method: 'POST', cache: 'no-store',
    headers: { 'User-Agent': UA, 'Content-Type': 'application/json', Accept: 'application/json, text/event-stream', Authorization: 'Bearer ' + token },
    body: JSON.stringify({ jsonrpc: '2.0', id: 1, method: 'tools/call', params: { name, arguments: args } }),
    signal: AbortSignal.timeout(25000),
  }))
  if (r.status === 401 && reauth) { await accessToken(true); return mcpCall(name, args, tries, false) }
  if (r.status === 429 || r.status === 503) {
    if (tries > 1) {
      const ra = Number(r.headers.get('retry-after')) || 0
      await sleep(Math.min(8000, Math.max(ra * 1000, 1200 * (6 - tries) + Math.random() * 600)))
      return mcpCall(name, args, tries - 1, reauth)
    }
    throw new Error('rate limited')
  }
  if (!r.ok) throw new Error('mcp ' + r.status)
  const txt = await r.text()
  const line = txt.split('\n').find(l => l.startsWith('data:'))
  const j = JSON.parse(line ? line.slice(5).trim() : txt)
  if (j.error || j.result?.isError) throw new Error('mcp error')
  const t = j.result?.content?.[0]?.text
  try { return JSON.parse(t) } catch { return t }
}

// ---- search ------------------------------------------------------------------------------------------------
export interface SearchArgs { location: string; lat?: number; lng?: number; checkIn: string; checkOut: string; nights: number; rooms: string[] }

// nightly price per room in USD; the MCP only returns the top 5 per call, so slices of the price range are searched.
const EDGES = [0, 35, 50, 65, 80, 100, 125, 155, 195, 250, 330, 450, 700, 1200, 100000]
export const GROUPS: Array<[number, number]> = [[0, 3], [3, 5], [5, 7], [7, 9], [9, 11], [11, 14]] // index ranges into EDGES

const cache = new Map<string, { at: number; hotels: HotelRow[] }>()
const TTL = 15 * 60 * 1000

function norm(h: any, nights: number): HotelRow | null {
  const total = Number(h?.totalPriceAllRoomsUSD ?? h?.totalPrice), id = String(h?.hotelId || '')
  if (!id || !h?.name || !Number.isFinite(total) || total <= 0 || nights < 1) return null
  if (h.currency && String(h.currency).toUpperCase() !== 'USD') return null
  // an implausible nightly price for the star class is an upstream data glitch: never shown
  const night = total / nights, st = Number(h.star) || 0
  if ((st <= 3 && night > 1500) || (st === 4 && night > 3000)) return null
  const img = String(h.imageUrl || h.thumbnail || '')
  const rating = Number(h.rating)
  return {
    id, name: String(h.name), img: /^https:\/\//.test(img) ? img : '',
    rating: Number.isFinite(rating) && rating > 0 ? rating : null, reviews: Number(h.totalReviews) || 0, stars: Math.max(0, Math.min(5, Number(h.star) || 0)),
    address: String(h.address || ''), headline: String(h.headline || ''),
    usdNight: total / nights, usdTotal: total,
    desc: String(h.location || '').replace(/\s+/g, ' ').trim().slice(0, 700),
    fac: Array.isArray(h.facilityIds) ? h.facilityIds.filter((x: unknown) => typeof x === 'string').slice(0, 40) : [],
    freeCancel: h.refundability === 'refundable' && (h.cancellation?.cancellableNow === true || h.cancellation?.is_cancellable_now === true),
  }
}

type Band = { rows: HotelRow[]; complete: boolean }

async function band(a: SearchArgs, lo: number, hi: number, depth: number): Promise<Band> {
  const perRoom = a.rooms.length
  const args: Record<string, unknown> = {
    location: a.location, checkIn: a.checkIn, checkOut: a.checkOut, rooms: a.rooms, response_format: 'json',
    minPrice: Math.floor(lo * a.nights * perRoom), maxPrice: Math.ceil(hi * a.nights * perRoom),
  }
  if (a.lat != null && a.lng != null) { args.lat = a.lat; args.lng = a.lng }
  let out: any = null, ok = false
  for (let k = 0; k < 2 && !ok; k++) {
    try {
      out = await mcpCall('travala_search_hotel', args); ok = true
      // an empty slice is retried once after a pause: an upstream hiccup looks the same as a truly empty price band
      if (k === 0 && (!out || typeof out === 'string' || !Array.isArray(out.hotels) || out.hotels.length === 0)) { ok = false; await sleep(1500) }
    } catch { if (k === 0) await sleep(2000) }
  }
  if (!out || typeof out === 'string' || !Array.isArray(out.hotels)) {
    // a text reply ("No hotels found") after the retry is a real empty slice; a thrown error is not
    return { rows: [], complete: typeof out === 'string' && /no hotels found/i.test(out) }
  }
  const rows = out.hotels.map((h: any) => norm(h, a.nights)).filter(Boolean) as HotelRow[]
  // a full page means there may be more in this slice: split it once
  if (out.hotels.length >= 5 && depth < 1 && hi - lo > 12 && hi < 100000) {
    const mid = (lo + hi) / 2
    const [x, y] = await Promise.all([band(a, lo, mid, depth + 1), band(a, mid, hi, depth + 1)])
    return { rows: [...rows, ...x.rows, ...y.rows], complete: x.complete && y.complete }
  }
  return { rows, complete: true }
}

async function pool<T, R>(items: T[], n: number, f: (x: T) => Promise<R>): Promise<R[]> {
  const out: R[] = new Array(items.length); let i = 0
  await Promise.all(Array.from({ length: Math.min(n, items.length) }, async () => { while (i < items.length) { const k = i++; out[k] = await f(items[k]) } }))
  return out
}

/** Live hotels for one slice (group) of the price range. Only a complete slice is cached (15 minutes); a partial one is returned flagged and never stored. */
export async function searchGroup(a: SearchArgs, group: number): Promise<{ hotels: HotelRow[]; complete: boolean }> {
  const gr = GROUPS[group]
  if (!gr) return { hotels: [], complete: true }
  const key = [a.location, a.lat, a.lng, a.checkIn, a.checkOut, a.rooms.join('/'), group].join('|')
  const hit = cache.get(key)
  if (hit && Date.now() - hit.at < TTL) return { hotels: hit.hotels, complete: true }
  const bands: Array<[number, number]> = []
  for (let i = gr[0]; i < gr[1]; i++) bands.push([EDGES[i], EDGES[i + 1]])
  const res = await pool(bands, 3, ([lo, hi]) => band(a, lo, hi, 0))
  const seen = new Set<string>(), hotels: HotelRow[] = []
  for (const r of res.flatMap(x => x.rows)) if (!seen.has(r.id)) { seen.add(r.id); hotels.push(r) }
  const complete = res.every(x => x.complete)
  if (complete) {
    if (cache.size > 300) cache.delete(cache.keys().next().value as string)
    cache.set(key, { at: Date.now(), hotels })
  }
  return { hotels, complete }
}

/** Read-only room/rate packages for one hotel (travala_search_package). Raw JSON, normalised by the caller. */
export async function packagesRaw(hotelId: string, a: Pick<SearchArgs, 'checkIn' | 'checkOut' | 'rooms' | 'location' | 'lat' | 'lng'>): Promise<any> {
  // package search needs the session from a hotel search of the same stay
  const args: Record<string, unknown> = { location: a.location, checkIn: a.checkIn, checkOut: a.checkOut, rooms: a.rooms, response_format: 'json' }
  if (a.lat != null && a.lng != null) { args.lat = a.lat; args.lng = a.lng }
  const s = await mcpCall('travala_search_hotel', args)
  const sessionId = s && typeof s === 'object' ? s.sessionId : undefined
  return mcpCall('travala_search_package', { hotelId, sessionId, checkIn: a.checkIn, checkOut: a.checkOut, rooms: a.rooms, response_format: 'json' })
}
