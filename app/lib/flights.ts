/** Flights tab: partner deep-link builders (zero AI, no network). Formats found by reading each partner's own
 *  search form code (see NOTES.md, 2026-12-02 Flights). Affiliate wrapping uses data/affiliate_links.json
 *  templates (passed in), Aviasales uses the Travelpayouts tp.media redirect with our marker. */

export type Cabin = 'economy' | 'premium' | 'business' | 'first'
export interface FlightQuery {
  from: string; to: string
  fromCity?: boolean; toCity?: boolean   // IATA city (metro) codes such as LON, STO: Travala originType=city
  depart: string            // YYYY-MM-DD
  ret?: string              // YYYY-MM-DD, empty = one way
  adults: number; children: number; infants: number
  cabin: Cabin
}

export const TP_MARKER = '815643'
export const IATA_RE = /^[A-Z]{3}$/
export const AREA_RE = /^\*[A-Z]{2}(?:-[A-Z]{2})?$/
export function isOriginCode(s: string): boolean { return IATA_RE.test(s) || AREA_RE.test(s) }
export const DATE_RE = /^\d{4}-\d{2}-\d{2}$/
export const MONTH_RE = /^\d{4}-(0[1-9]|1[0-2])$/

const TRAVALA_CABIN: Record<Cabin, string> = { economy: 'Economy', premium: 'Premium Economy', business: 'Business', first: 'First' }
const AA_CABIN: Record<Cabin, string> = { economy: 'Y', premium: 'W', business: 'C', first: 'F' }
const AVIA_CABIN: Record<Cabin, string> = { economy: '', premium: 'w', business: 'c', first: 'f' }

export function validQuery(q: FlightQuery): boolean {
  return isOriginCode(q.from) && IATA_RE.test(q.to) && q.from !== q.to && DATE_RE.test(q.depart) && (!q.ret || DATE_RE.test(q.ret))
}

/** https://www.travala.com/flights/search?from=ARN&to=LIS&originType=airport&destinationType=airport&depart=..&return=..&adults=1&kids=0&infants=0&class=Economy */
export function travalaUrl(q: FlightQuery): string {
  const p = new URLSearchParams({ from: q.from, to: q.to, originType: q.fromCity ? 'city' : 'airport', destinationType: q.toCity ? 'city' : 'airport', depart: q.depart })
  if (q.ret) p.set('return', q.ret)
  p.set('adults', String(q.adults)); p.set('kids', String(q.children)); p.set('infants', String(q.infants)); p.set('class', TRAVALA_CABIN[q.cabin])
  return 'https://www.travala.com/flights/search?' + p.toString()
}

/** https://www.alternativeairlines.com/flights/ARN-LIS?outbound=..&return=..&adults=1&children=0&infants=0&class=Y&currency=USD */
export function alternativeUrl(q: FlightQuery, currency = 'USD'): string {
  const p = new URLSearchParams({ outbound: q.depart })
  if (q.ret) p.set('return', q.ret)
  p.set('adults', String(q.adults)); p.set('children', String(q.children)); p.set('infants', String(q.infants)); p.set('class', AA_CABIN[q.cabin]); p.set('currency', currency)
  return `https://www.alternativeairlines.com/flights/${q.from}-${q.to}?` + p.toString()
}

/** Aviasales search path: ORIGIN DDMM DEST [DDMM] + class letter (c/w/f, none for economy) + adults, children, infants digits. */
export function aviasalesPath(q: FlightQuery): string {
  const dm = (d: string) => d.slice(8, 10) + d.slice(5, 7)
  const pax = String(q.adults) + (q.children || q.infants ? String(q.children) : '') + (q.infants ? String(q.infants) : '')
  return `/search/${q.from}${dm(q.depart)}${q.to}${q.ret ? dm(q.ret) : ''}${AVIA_CABIN[q.cabin]}${pax}`
}

export function tpMedia(aviasalesUrl: string): string {
  return `https://tp.media/r?marker=${TP_MARKER}&p=4114&campaign_id=100&u=${encodeURIComponent(aviasalesUrl)}`
}
export function aviasalesUrl(q: FlightQuery): string { return tpMedia('https://www.aviasales.com' + aviasalesPath(q)) }

/** Result row link from the Travelpayouts API ("/search/ARN0102LIS1?t=..."); anything else is refused. */
export function aviasalesRowUrl(link: string): string {
  if (!/^\/search\/[A-Z0-9]+(\?[^\s]*)?$/.test(link)) return ''
  return tpMedia('https://www.aviasales.com' + link)
}

export function wrapTemplate(template: string, url: string): string {
  return template.split('{url_encoded}').join(encodeURIComponent(url)).split('{url}').join(url)
}

export interface FlightRow {
  airline: string; flight: string; origin: string; destination: string
  price: number; departAt: string; returnAt: string
  transfers: number; returnTransfers: number; durationTo: number; durationBack: number
  foundAt: string           // YYYY-MM-DD, from the API's own search_date; '' when absent
  link: string
  /** Calibrated Travala estimate in the response currency; omitted when the segment has too little data. */
  e?: number; lo?: number; hi?: number
  /** When true, show the lo–hi range as the primary figure instead of a single “about” price. */
  uncertain?: boolean
}
export interface PricesResponse {
  enabled: boolean
  currency?: string; rate?: number; usdRate?: number; rates?: Record<string, number>; ratesAt?: string
  mode?: 'exact' | 'nearby'
  rows?: FlightRow[]
  error?: string
}

export const CURRENCIES = ['USD', 'EUR', 'GBP', 'SEK', 'NOK', 'DKK', 'CHF', 'CAD', 'AUD', 'PLN', 'CZK', 'JPY'] as const
const CUR_BY_COUNTRY: Record<string, string> = {
  SE: 'SEK', NO: 'NOK', DK: 'DKK', CH: 'CHF', GB: 'GBP', IE: 'EUR', DE: 'EUR', FR: 'EUR', ES: 'EUR', IT: 'EUR', NL: 'EUR', PT: 'EUR', AT: 'EUR', BE: 'EUR', FI: 'EUR',
  GR: 'EUR', CA: 'CAD', AU: 'AUD', PL: 'PLN', CZ: 'CZK', JP: 'JPY',
}
export function currencyForCountry(cc?: string): string { return CUR_BY_COUNTRY[(cc || '').toUpperCase()] || 'USD' }

/** Popular routes by detected country: home hub -> well-known destinations. */
const HUB: Record<string, string> = {
  SE: 'ARN', NO: 'OSL', DK: 'CPH', FI: 'HEL', DE: 'FRA', FR: 'CDG', ES: 'MAD', IT: 'FCO', NL: 'AMS', PT: 'LIS', GB: 'LHR', IE: 'DUB', CH: 'ZRH', AT: 'VIE', BE: 'BRU',
  PL: 'WAW', CZ: 'PRG', GR: 'ATH', US: 'JFK', CA: 'YYZ', MX: 'MEX', BR: 'GRU', AR: 'EZE', AU: 'SYD', NZ: 'AKL', JP: 'HND', KR: 'ICN', SG: 'SIN', TH: 'BKK', AE: 'DXB',
  TR: 'IST', IN: 'DEL', ZA: 'JNB', PY: 'ASU', CO: 'BOG', CL: 'SCL',
}
const DESTS = ['LHR', 'CDG', 'BCN', 'LIS', 'FCO', 'ATH', 'IST', 'DXB', 'BKK', 'JFK', 'LAX', 'MIA', 'CUN', 'SIN', 'HND']
export function popularRoutes(cc?: string): Array<[string, string]> {
  const home = HUB[(cc || '').toUpperCase()] || 'LHR'
  return DESTS.filter(d => d !== home).slice(0, 8).map(d => [home, d] as [string, string])
}

export interface CalendarResponse {
  enabled: boolean
  currency?: string
  rate?: number; usdRate?: number; rates?: Record<string, number>
  kind?: 'depart' | 'return'
  days?: Record<string, number>   // YYYY-MM-DD -> cached fare (for relative colour); absent day = no data
  est?: Record<string, number>    // calibrated point estimate in `currency`, only when the segment is reliable
  error?: string
}

export interface ExploreItem {
  d: string      // destination city code
  a: string      // airport code of the fare
  p: number      // cheapest known cached fare in `currency` (not shown as a bookable price)
  dep: string    // YYYY-MM-DD
  ret: string    // YYYY-MM-DD or ''
  f: string      // YYYY-MM-DD the fare was seen (search_date), '' if absent
  n: number      // stops on the way out
  dur?: number   // total duration minutes
  airline?: string
  e?: number; lo?: number; hi?: number  // calibrated Travala estimate, omitted when unreliable
  uncertain?: boolean
}
export interface ExploreResponse {
  enabled: boolean
  currency?: string
  rate?: number       // price of 1 BTC in `currency`
  usdRate?: number    // price of 1 BTC in USD
  rates?: Record<string, number>
  items?: ExploreItem[]
  error?: string
}

/** Region ids offered in the destination field next to "Anywhere". */
export const REGIONS = ['europe', 'asia', 'middleEast', 'africa', 'northAmerica', 'caribbean', 'southAmerica', 'oceania'] as const
export type RegionId = typeof REGIONS[number]
const R: Record<RegionId, string> = {
  europe: 'AD AL AT AX BA BE BG BY CH CY CZ DE DK EE ES FI FO FR GB GG GI GR HR HU IE IM IS IT JE LI LT LU LV MC MD ME MK MT NL NO PL PT RO RS RU SE SI SJ SK SM TR UA VA XK',
  middleEast: 'AE BH IL IQ IR JO KW LB OM PS QA SA SY YE',
  asia: 'AF AM AZ BD BN BT CN GE HK ID IN JP KG KH KP KR KZ LA LK MM MN MO MV MY NP PH PK SG TH TJ TL TM TW UZ VN',
  africa: 'DZ AO BJ BW BF BI CM CV CF TD KM CG CD CI DJ EG GQ ER SZ ET GA GM GH GN GW KE LS LR LY MG MW ML MR MU YT MA MZ NA NE NG RE RW ST SN SC SL SO ZA SS SD TZ TG TN UG EH ZM ZW SH',
  northAmerica: 'US CA MX GL BM PM BZ CR SV GT HN NI PA',
  caribbean: 'AG AI AW BB BS CU CW DM DO GD GP HT JM KN KY LC MQ MS PR SX TC TT VC VG VI BL MF BQ',
  southAmerica: 'AR BO BR CL CO EC FK GF GY PE PY SR UY VE',
  oceania: 'AS AU CK FJ FM GU KI MH MP NC NR NU NZ PF PG PN PW SB TK TO TV VU WF WS',
}
const REGION_OF: Record<string, RegionId> = {}
for (const [id, list] of Object.entries(R)) for (const cc of list.split(' ')) REGION_OF[cc] = id as RegionId
export function regionOfCountry(cc: string): RegionId | '' { return REGION_OF[(cc || '').toUpperCase()] || '' }
