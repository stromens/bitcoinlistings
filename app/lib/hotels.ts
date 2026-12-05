/** Shared (client + server) hotels types and helpers. */
export const HOTEL_CURRENCIES = ['USD', 'EUR', 'GBP', 'SEK', 'NOK', 'DKK', 'CHF', 'CAD', 'AUD', 'PLN', 'CZK', 'JPY'] as const
export const MAX_NIGHTS = 30

export interface HotelRow {
  id: string
  name: string
  img: string
  rating: number | null      // 0-10 guest rating
  reviews: number
  stars: number              // 0-5
  address: string
  headline: string
  usdNight: number           // total stay for all rooms / nights, USD, straight from the live result
  usdTotal: number
  freeCancel: boolean
  desc: string               // Travala's own overview text for the hotel
  fac: string[]              // Travala facility ids exactly as returned (e.g. SWIMMING_POOL)
}

export interface HotelSearchResponse {
  ok: boolean
  error?: string
  hotels: HotelRow[]
  nights: number
  rates?: Record<string, number>
  group?: number
  partial?: boolean
  groups?: number
}

export const DATE_RE = /^\d{4}-\d{2}-\d{2}$/

export function nightsBetween(a: string, b: string): number {
  if (!DATE_RE.test(a) || !DATE_RE.test(b)) return 0
  const [y1, m1, d1] = a.split('-').map(Number), [y2, m2, d2] = b.split('-').map(Number)
  return Math.round((Date.UTC(y2, m2 - 1, d2) - Date.UTC(y1, m1 - 1, d1)) / 86400000)
}

/** travala.com hotel page: /hotel/<name-slug>-<hotelId>. */
export function travalaHotelUrl(name: string, id: string, stay?: { checkIn: string; checkOut: string; rooms: string[] }): string {
  const slug = name.toLowerCase().normalize('NFKD').replace(/\p{M}+/gu, '').replace(/[^a-z0-9 -]+/g, '').trim().replace(/\s/g, '-').replace(/^-+|-+$/g, '')
  const base = `https://www.travala.com/hotel/${slug ? slug + '-' : ''}${id}`
  if (!stay) return base
  // Travala's own deep link: check_in / check_out (YYYY-MM-DD) and r1, r2, ... = adults[,child ages] per room
  const q = new URLSearchParams({ check_in: stay.checkIn, check_out: stay.checkOut })
  stay.rooms.forEach((r, i) => q.set('r' + (i + 1), r))
  return base + '?' + q.toString()
}

export function wrapTemplate(template: string, url: string): string {
  return template.split('{url_encoded}').join(encodeURIComponent(url)).split('{url}').join(url)
}

const CUR_BY_COUNTRY: Record<string, string> = {
  SE: 'SEK', NO: 'NOK', DK: 'DKK', CH: 'CHF', GB: 'GBP', IE: 'EUR', DE: 'EUR', FR: 'EUR', ES: 'EUR', IT: 'EUR', NL: 'EUR', PT: 'EUR', AT: 'EUR', BE: 'EUR', FI: 'EUR',
  GR: 'EUR', CA: 'CAD', AU: 'AUD', PL: 'PLN', CZ: 'CZK', JP: 'JPY',
}
export function hotelCurrencyForCountry(cc?: string): string { return CUR_BY_COUNTRY[(cc || '').toUpperCase()] || 'USD' }

export const FACILITIES: Array<[string, string]> = [
  ['SWIMMING_POOL', 'Pool'], ['WIFI', 'Wi-Fi'], ['PARKING', 'Parking'], ['GYM', 'Gym'], ['SPA', 'Spa'], ['AIRPORT_TRANSFERS', 'Airport transfers'],
  ['DINING_SERVICES', 'Dining'], ['LAUNDRY', 'Laundry'], ['CHILD_CARE', 'Child care'], ['ACCESSIBLE_FACILITIES', 'Accessible'], ['NON_SMOKING', 'Non-smoking'],
]

export interface RoomRow { id: string; name: string; meal: string; refundable: boolean | null; usdNight: number; usdTotal: number; imgs: string[]; amenities: string[] }
