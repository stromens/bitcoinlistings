import type { ShipInfo } from '@/lib/search/engine'
import { shipState } from '@/lib/shipto'
import shiptoData from '@/data/shipto.json'
const SHIPTO_SHOPS = (shiptoData as unknown as { shops: Record<string, { y?: string[]; w?: 1 }> }).shops || {}
/** Shipping-region filters based on each shop's stated shipsTo text and, if needed, its country. */

export const SHIP_REGIONS = [
  { id: 'eu-ch', label: 'EU & Switzerland' },
  { id: 'us', label: 'United States' },
  { id: 'uk-ie', label: 'United Kingdom & Ireland' },
  { id: 'ca', label: 'Canada' },
  { id: 'au-nz', label: 'Australia & New Zealand' },
  { id: 'worldwide', label: 'Worldwide' },
] as const

export type ShipRegionId = (typeof SHIP_REGIONS)[number]['id']

const EU_CODES = new Set([
  'AT', 'BE', 'BG', 'HR', 'CY', 'CZ', 'DK', 'EE', 'FI', 'FR', 'DE', 'GR', 'HU',
  'IE', 'IT', 'LV', 'LT', 'LU', 'MT', 'NL', 'PL', 'PT', 'RO', 'SK', 'SI', 'ES', 'SE',
])
const EU_NAMES = [
  'austria', 'belgium', 'bulgaria', 'croatia', 'cyprus', 'czechia', 'czech republic',
  'denmark', 'estonia', 'finland', 'france', 'germany', 'greece', 'hungary', 'ireland',
  'italy', 'latvia', 'lithuania', 'luxembourg', 'malta', 'netherlands', 'holland',
  'poland', 'portugal', 'romania', 'slovakia', 'slovenia', 'spain', 'sweden',
]

function norm(s: string) {
  return (s || '').toLowerCase().replace(/&/g, ' and ').replace(/[’']/g, '').replace(/\s+/g, ' ').trim()
}

export function shipsWorldwide(shipsTo?: string | null): boolean {
  const t = norm(shipsTo || '')
  if (!t) return false
  if (/except mexico, russia and korea/.test(t)) return true
  if (/\bworldwide\b|\ball over the world\b|\bacross the (globe|world)\b|\bthe world\b|\bglobally\b|\bglobal shipping\b/.test(t)) return true
  if (/\brest of the world\b|\bmost countries\b|\bmany countries\b|\bover \d+ countries\b|\b\d+ countries\b/.test(t)) return true
  if (/\binternational(ly)?\b/.test(t) && !/\bno international\b/.test(t)) return true
  return false
}

function textMentionsEUCH(t: string): boolean {
  if (/\beu\b|\beea\b|\befta\b|european union|\beurope\b/.test(t)) return true
  if (/\bswitzerland\b|\bswiss\b/.test(t)) return true
  return EU_NAMES.some(n => t.includes(n))
}

function textMentionsUS(t: string): boolean {
  if (/\bunited states\b|\bu\.?s\.?a\.?\b|\bu\.s\.\b|\busa\b|\bus-only\b|\bus only\b/.test(t)) return true
  if (/\b48 contiguous\b|\b50 united states\b|\bnorth america\b/.test(t)) return true
  return false
}

function textMentionsUKIE(t: string): boolean {
  return /\bunited kingdom\b|\bgreat britain\b|\bengland\b|\bscotland\b|\bwales\b|\buk\b|\bireland\b|\beire\b/.test(t)
}

function textMentionsCA(t: string): boolean {
  return /\bcanada\b|\bcanadian\b|\bnorth america\b/.test(t)
}

function textMentionsAUNZ(t: string): boolean {
  return /\baustralia\b|\bnew zealand\b|\bnz\b/.test(t)
}

export function shopShipsToRegion(
  region: string,
  opts: { shipsTo?: string | null; countryCode?: string | null },
): boolean {
  if (!region || region === 'all') return true
  const t = norm(opts.shipsTo || '')
  const cc = (opts.countryCode || '').toUpperCase()
  const world = shipsWorldwide(opts.shipsTo)

  if (region === 'worldwide') return world

  // A shop that ships worldwide is included in every regional filter.
  if (world) return true

  if (region === 'eu-ch') {
    if (textMentionsEUCH(t)) return true
    if (!t && (EU_CODES.has(cc) || cc === 'CH')) return true
    return false
  }
  if (region === 'us') {
    if (textMentionsUS(t)) return true
    if (!t && cc === 'US') return true
    return false
  }
  if (region === 'uk-ie') {
    if (textMentionsUKIE(t)) return true
    if (!t && (cc === 'GB' || cc === 'IE' || cc === 'UK')) return true
    return false
  }
  if (region === 'ca') {
    if (textMentionsCA(t)) return true
    if (!t && cc === 'CA') return true
    return false
  }
  if (region === 'au-nz') {
    if (textMentionsAUNZ(t)) return true
    if (!t && (cc === 'AU' || cc === 'NZ')) return true
    return false
  }
  return false
}

// ---------------------------------------------------------------------------------------------
// UNKNOWN (2026-12-02, the maintainer): countries are set ONLY from a real checkout / cart country list or a platform
// shipping-zone API (checkout, woo-checkout, woo-rates, shopify-zones) or a manual override. Text (policy pages, the listing's
// shipsTo words, a postal address) never sets countries; such shops have no `ship` and no `shipsTo` in the index (tools/build_index.py ship_field).
// An unknown shop matches ONLY its own home country ('home') in ships= filters and shows no Ships-to: it is not widened to
// 'worldwide' or to other countries by any text, and it is not hidden from its home country.
//
// Per-country "Ships to" (2026-12-01). Evidence comes from each shop's own site, see
// tools/ship_countries.py: checkout (the Country/Region list in the shop's real checkout, best), woo-checkout (older name), woo-rates;
// shopify-zones (the shop's Shopify shipping zones,
// /meta.json); 'domestic' = only the shop's own store address is known (ships within it, others unknown);
// 'digital' = digital goods / services, no shipping (w = the shop says it delivers online/worldwide). Regions are never expanded into a country
// list in the data; a region-only shop matches the region's countries here and is labelled so.

const EU27 = ['AT','BE','BG','HR','CY','CZ','DK','EE','FI','FR','DE','GR','HU','IE','IT','LV','LT','LU','MT','NL','PL','PT','RO','SK','SI','ES','SE']
export const REGION_COUNTRIES: Record<string, string[]> = {
  EU: EU27,
  EEA: [...EU27, 'IS', 'LI', 'NO'],
  EUROPE: [...EU27, 'AL','AD','BY','BA','FO','GI','GG','IS','IM','JE','XK','LI','MD','MC','ME','MK','NO','RU','SM','RS','CH','UA','GB','VA','AX'],
  NORDICS: ['DK', 'FI', 'IS', 'NO', 'SE', 'FO', 'AX'],
  NA: ['US', 'CA', 'MX'],
  GCC: ['AE', 'SA', 'QA', 'KW', 'BH', 'OM'],
  LATAM: ['AR','BO','BR','CL','CO','CR','CU','DO','EC','SV','GT','HN','MX','NI','PA','PY','PE','UY','VE'],
  SADC: ['ZA','BW','NA','LS','SZ','ZW','MZ','ZM','MW','AO','MG','MU','SC','TZ','CD','KM'],
}
export const REGION_LABEL: Record<string, string> = {
  EU: 'EU', EEA: 'EEA', EUROPE: 'Europe', NORDICS: 'Nordics', NA: 'North America', GCC: 'Gulf states',
  LATAM: 'Latin America', SADC: 'Southern Africa', INTL: 'International',
}

export type ShipMatch = { level: 'country' | 'region' | 'worldwide' | 'home' | 'domestic' | 'digital' | 'unknown'; region?: string; online?: boolean; service?: boolean } | null

export function isCountryCode(v: string | null | undefined): boolean {
  return !!v && /^[A-Z]{2}$/.test(v)
}

/** Does the shop ship to ISO country `cc`? Uses ONLY app/data/shipto.json (checkout / cart country lists and platform
 *  shipping-zone APIs). yes / no / unknown. No home-country fallback and no text (shipsTo) inference:
 *  unknown stays unknown. Callers decide whether to include unknown shops (toggle, default on). */
export function shopShipsToCountry(
  cc: string,
  opts: { shopId?: string | null; ship?: ShipInfo | null; shipsTo?: string | null; countryCode?: string | null },
): ShipMatch {
  if (!opts.shopId) return null
  const st = shipState(opts.shopId, cc)
  if (st === 'yes') {
    const e = SHIPTO_SHOPS[opts.shopId]
    const inList = !!e?.y?.includes((cc || '').toUpperCase())
    return inList || !e?.w ? { level: 'country' } : { level: 'worldwide' }
  }
  if (st === 'unknown') return { level: 'unknown' }
  return null
}

/** Region quick groups (EU & Switzerland, US...) keep the old text rule and also take the new evidence. */
const GROUP_COUNTRIES: Record<string, string[]> = {
  'eu-ch': [...EU27, 'CH'], us: ['US'], 'uk-ie': ['GB', 'IE'], ca: ['CA'], 'au-nz': ['AU', 'NZ'],
}
export function shopShipsTo(
  value: string,
  opts: { shopId?: string | null; ship?: ShipInfo | null; shipsTo?: string | null; countryCode?: string | null },
): ShipMatch {
  if (!value || value === 'all') return { level: 'country' }
  if (isCountryCode(value)) return shopShipsToCountry(value, opts)
  const group = GROUP_COUNTRIES[value]
  if (group) {
    let unknown = false
    for (const c of group) {
      const m = shopShipsToCountry(c, opts)
      if (m && m.level !== 'unknown') return m
      if (m) unknown = true
    }
    return unknown ? { level: 'unknown' } : null
  }
  if (value === 'worldwide') {
    const e = opts.shopId ? SHIPTO_SHOPS[opts.shopId] : undefined
    return e?.w ? { level: 'worldwide' } : null
  }
  return null
}
