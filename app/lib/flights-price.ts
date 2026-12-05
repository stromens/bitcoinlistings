/** Apply the offline Travala-price calibration (USD multiplier + offset by segment, optional carrier / lead-time / cache-age factors). No AI, no network. */

import model from '../data/flights_price_model.json'
import geo from '../public/flights/geo.json'

export type PriceSeg = { a: number; b: number; lo: number; hi: number; n: number; ok: boolean }
type PriceModel = {
  currency: string
  minN: number
  lcc: string[]
  longKm?: number
  longMinutes?: number
  segments: Record<string, PriceSeg>
  carriers?: Record<string, number>
  leads?: Record<string, number>
  ages?: Record<string, number>
  global: PriceSeg
  heldout?: { n: number; medianPct: number; coverage: number | null; ok: boolean }
}

const M = model as PriceModel
const LCC = new Set((M.lcc || []).map(c => c.toUpperCase()))
const LONG_KM = M.longKm || 3500
const CARRIERS = M.carriers || {}
const LEADS = M.leads || {}
const AGES = M.ages || {}
const G = geo as unknown as { xy?: Record<string, number[]>; k?: Record<string, string> }
const XY = G.xy || {}
const AK = G.k || {}

export function isLcc(airline: string): boolean { return LCC.has((airline || '').toUpperCase()) }

function coord(code: string): [number, number] | null {
  const c = (code || '').toUpperCase()
  const pt = XY[AK[c] || c] || XY[c]
  return pt && pt.length >= 2 ? [pt[0], pt[1]] : null
}
export function distanceKm(a: string, b: string): number {
  const A = coord(a), B = coord(b)
  if (!A || !B) return 0
  const p = Math.PI / 180
  const dlat = (B[1] - A[1]) * p, dlon = (B[0] - A[0]) * p
  const h = Math.sin(dlat / 2) ** 2 + Math.cos(A[1] * p) * Math.cos(B[1] * p) * Math.sin(dlon / 2) ** 2
  return 2 * 6371 * Math.asin(Math.min(1, Math.sqrt(h)))
}
export function haulOf(from: string, to: string): 'long' | 'short' {
  return distanceKm(from, to) >= LONG_KM ? 'long' : 'short'
}
export function segKey(haul: 'long' | 'short', lcc: boolean): string { return `${haul}|${lcc ? 'lcc' : 'fs'}` }

function daysBetween(fromISO: string, toISO: string): number | null {
  if (!fromISO || !toISO) return null
  const a = Date.parse(fromISO.slice(0, 10) + 'T00:00:00Z')
  const b = Date.parse(toISO.slice(0, 10) + 'T00:00:00Z')
  if (!Number.isFinite(a) || !Number.isFinite(b)) return null
  return Math.round((b - a) / 86400000)
}

export function leadBin(depart?: string): string {
  const d = daysBetween(new Date().toISOString().slice(0, 10), (depart || '').slice(0, 10))
  if (d == null) return 'unk'
  if (d <= 14) return 'd0-14'
  if (d <= 45) return 'd15-45'
  if (d <= 90) return 'd46-90'
  return 'd91+'
}

export function ageBin(found?: string): string {
  const d = daysBetween((found || '').slice(0, 10), new Date().toISOString().slice(0, 10))
  if (d == null) return 'unk'
  if (d <= 0) return 'a0'
  if (d <= 1) return 'a1'
  return 'a2+'
}

export function segment(airline: string, from: string, to: string): PriceSeg | null {
  const s = M.segments?.[segKey(haulOf(from, to), isLcc(airline))]
  if (s?.ok) return s
  return null
}

export type EstimateOpts = { depart?: string; found?: string }

/** cacheAmount is already in `currency`. rates: price of 1 BTC in that currency and in USD. */
export function estimate(cacheAmount: number, airline: string, from: string, to: string, currency: string, rate?: number, usdRate?: number, opts?: EstimateOpts): { e: number; lo: number; hi: number; uncertain?: boolean } | null {
  const seg = segment(airline, from, to)
  if (!seg || !(cacheAmount > 0)) return null
  const toUsd = currency === 'USD' || !rate || !usdRate || !(rate > 0) ? 1 : usdRate / rate
  const usd = cacheAmount * toUsd
  let eUsd = seg.a * usd + seg.b
  const al = (airline || '').toUpperCase()
  const sk = segKey(haulOf(from, to), isLcc(airline))
  const cf = CARRIERS[`${sk}|${al}`] ?? CARRIERS[al]
  if (cf) eUsd *= cf
  const lb = leadBin(opts?.depart)
  const lf = LEADS[`${sk}|${lb}`] ?? LEADS[lb]
  if (lf) eUsd *= lf
  const af = AGES[ageBin(opts?.found)]
  if (af) eUsd *= af
  if (!(eUsd > 0)) return null
  const loUsd = Math.max(1, eUsd * seg.lo)
  const hiUsd = Math.max(loUsd + 1, eUsd * seg.hi)
  const back = 1 / toUsd
  const round = (n: number) => Math.round(n)
  const uncertain = !!(seg as { uncertain?: boolean }).uncertain || (seg.hi / Math.max(seg.lo, 0.01) >= 2.2)
  return { e: round(eUsd * back), lo: round(loUsd * back), hi: round(hiUsd * back), ...(uncertain ? { uncertain: true } : {}) }
}

export const modelHeldout = M.heldout
export const modelReady = !!(M.heldout?.ok)
