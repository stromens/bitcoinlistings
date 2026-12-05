/** Data for the admin-only prototypes: comparison pages (/best) and price-drop alert watches (/alerts).
 *  Files are written on the box by tools/build_prototypes.py and tools/price_alerts.py (zero AI tokens). */
import bestData from '@/data/prototypes/best.json'
import alertsData from '@/data/prototypes/alerts.json'
import { getDoc } from '@/lib/listings'
import { toPublic, type PublicProduct } from '@/lib/products'
import { fiatToSats, parseAmount } from '@/lib/money'

export type ProtoItem = {
  shop: string; shopSlug: string; title: string; path: string; img: string
  price: string; cur: string; stock: string; satsAtBuild?: number
}

export type BestPage = {
  slug: string; category: string; label: string; maxSats: number; title: string; h1: string
  totalUnder: number; shopsUnder: number; categoryTotal: number; items: ProtoItem[]
}

type BestData = { builtAt: string; indexBuiltAt?: string; pages: Record<string, BestPage> }
const BEST = bestData as unknown as BestData

export function bestPages(): BestPage[] {
  return Object.values(BEST.pages)
}
export function bestPage(slug: string): BestPage | null {
  return BEST.pages[slug] || null
}

export type AlertEvent = {
  at: string; type: 'drop'; satsBefore: number; satsAfter: number; pct: number
  priceBefore: string; priceAfter: string; cur: string; testData?: boolean
}
export type AlertWatch = {
  slug: string; shop: string; shopSlug: string; title: string; path: string; img: string
  email: string; createdAt: string; baselineSats: number; baselinePrice: string; baselineCur: string
  baselineAt: string; lastSats: number | null; lastPrice: string; lastCur: string; lastCheckedAt: string
  status: 'watching' | 'missing'; events: AlertEvent[]; simulatedBaseline?: boolean
}
type AlertsData = { updatedAt: string; dropThresholdPct: number; watches: AlertWatch[] }
const ALERTS = alertsData as unknown as AlertsData

export function alertWatches(): AlertWatch[] {
  return ALERTS.watches
}
export function alertWatch(slug: string): AlertWatch | null {
  return ALERTS.watches.find(w => w.slug === slug) || null
}
export const ALERT_THRESHOLD_PCT = ALERTS.dropThresholdPct

/** Stored catalog row -> public product card data (shop URL, image sizing, payment badge from vet records). */
export function protoProduct(it: ProtoItem | AlertWatch): PublicProduct | null {
  const d = getDoc(it.shop)
  if (!d) return null
  const price = 'price' in it ? it.price : it.lastPrice
  const cur = 'cur' in it ? it.cur : it.lastCur
  const stock = 'stock' in it ? it.stock : ''
  return toPublic(d, { title: it.title, path: it.path, img: it.img, price, currency: cur, stock })
}

/** Live sats for a shop-stated price. Null when the price, currency or rate is missing (never guessed). */
export function liveSats(price: string, cur: string, rates: Record<string, number> | null): number | null {
  const amount = parseAmount(price || '')
  if (amount == null || !cur || !rates) return null
  return fiatToSats(amount, cur, rates)
}

/** Comparison page products: live sats <= limit; order from the build (shop round-robin, cheapest first within shop). */
export function bestItemsLive(p: BestPage, rates: Record<string, number> | null): PublicProduct[] {
  const out: PublicProduct[] = []
  for (const it of p.items) {
    if (it.stock === 'out') continue
    const s = liveSats(it.price, it.cur, rates)
    if (rates && (s == null || s > p.maxSats)) continue
    const product = protoProduct(it)
    if (!product) continue
    out.push(product)
  }
  return out
}

export function satsLabel(n: number): string {
  return `${Math.round(n).toLocaleString('en-US')} sats`
}
