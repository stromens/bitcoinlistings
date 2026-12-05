import { shipState, type ShipState } from '@/lib/shipto'

/** Visitor "Ships to" default (the maintainer + region-first steer).
 *  Order of preference: explicit URL param > saved choice cookie (bls_ship) > x-vercel-ip-country.
 *  'all' = the visitor turned the filter off (any country).
 *  Only known ships-to data hides a shop: known-no is hidden, unknown stays visible but ranks below known-yes.
 *  Visitors in EU27 + CH, NO, IS, LI: in-region shops first within each ships-to tier.
 *  For CH/NO/IS/LI visitors, shops based in the visitor's own country rank first (EU<->EFTA orders still go through customs). */

export const SHIP_COOKIE = 'bls_ship'

export const EU27 = new Set([
  'AT', 'BE', 'BG', 'HR', 'CY', 'CZ', 'DK', 'EE', 'FI', 'FR', 'DE', 'GR', 'HU', 'IE', 'IT',
  'LV', 'LT', 'LU', 'MT', 'NL', 'PL', 'PT', 'RO', 'SK', 'SI', 'ES', 'SE',
])

/** Switzerland, Norway, Iceland, Liechtenstein. */
export const EFTA4 = new Set(['CH', 'NO', 'IS', 'LI'])

/** EU27 + CH, NO, IS, LI. Visitors from these 31 countries get in-region shops first (Top picks and browse/search). */
export const EURO_REGION = new Set([...EU27, ...EFTA4])

const isCC = (v: string) => /^[A-Z]{2}$/.test(v)

export type ShipChoice = { cc: string; source: 'url' | 'cookie' | 'ip' | 'none' }

/** urlParam: raw URL value (undefined = absent). Region groups / unknown tokens in the URL count as an explicit choice. */
export function resolveShipChoice(urlParam: string | null | undefined, cookie: string | null | undefined, ip: string | null | undefined): ShipChoice {
  if (urlParam != null && urlParam !== '') {
    const u = urlParam.toUpperCase()
    if (u === 'ALL') return { cc: '', source: 'url' }
    return { cc: isCC(u) ? u : urlParam, source: 'url' }
  }
  const c = (cookie || '').toUpperCase()
  if (c === 'ALL') return { cc: '', source: 'cookie' }
  if (isCC(c)) return { cc: c, source: 'cookie' }
  const g = (ip || '').toUpperCase()
  if (isCC(g) && g !== 'XX' && g !== 'T1') return { cc: g, source: 'ip' }
  return { cc: '', source: 'none' }
}

/** yes / no / unknown for shop `shopId` and visitor country `cc`, with the maintainer statements and digital goods applied. */
export function visitorShipState(shopId: string, cc: string): ShipState {
  const c = (cc || '').toUpperCase()
  if (!isCC(c)) return 'unknown'
  return shipState(shopId, c)
}

/** Shop is based in EU27, CH, NO, IS, LI, or recorded as 'EU'. Empty and WW do not count. */
export function isInRegion(shopCountryCode: string | null | undefined): boolean {
  const c = (shopCountryCode || '').toUpperCase()
  return c === 'EU' || EURO_REGION.has(c)
}

/** Same as isInRegion (region is EU27 + CH/NO/IS/LI, not EU27 only). */
export const isEuBased = isInRegion

export function isEuroRegionVisitor(visitorCC: string | null | undefined): boolean {
  return EURO_REGION.has((visitorCC || '').toUpperCase())
}

/** Rank tier (lower first). Known-no should already be filtered out.
 *  For region visitors: known-yes before unknown; within a ships-to tier, own-country (CH/NO/IS/LI visitors only),
 *  then other in-region shops, then the rest. */
export function shipTier(visitorCC: string, state: ShipState, shopCountryCode: string | null | undefined): number {
  const known = state === 'yes' ? 0 : 1
  const vis = (visitorCC || '').toUpperCase()
  if (!EURO_REGION.has(vis)) return known
  const shop = (shopCountryCode || '').toUpperCase()
  let geo = 2
  if (isInRegion(shop)) geo = 1
  if (EFTA4.has(vis) && shop === vis) geo = 0
  return known * 3 + geo
}

/** Stable reorder by ship tier. */
export function orderByShipTier<T>(list: T[], tierOf: (x: T) => number): T[] {
  return list.map((x, i) => ({ x, i, t: tierOf(x) })).sort((a, b) => a.t - b.t || a.i - b.i).map(o => o.x)
}
