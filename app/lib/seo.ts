/**
 * SEO helpers: one source for counts, guards and title/description templates.
 * Zero AI, no runtime network. Every number comes from the index data; empty fields drop their clause.
 * Wording rules (the maintainer): no "verified"/"checked"/"tested", no processor names, no claims the data cannot back.
 */
import { DOCS } from '@/lib/listings'
import { isAdultDoc } from '@/lib/adult'
import { getVet, acceptsLightning } from '@/lib/vet'
import seoCounts from '@/data/seo-counts.json'
import type { SearchDoc } from '@/lib/search/engine'
import { isoSchemaPrice } from '@/lib/money'

/** Crawlers and link-preview bots: always served the English page (no IP or cookie based language). */
export const BOT_UA_RE = /bot|crawl|spider|slurp|googlebot|google-inspectiontool|googleother|adsbot|mediapartners|storebot|bingpreview|duckduckgo|yandex|baidu|applebot|petalbot|ahrefs|semrush|mj12|dotbot|facebookexternalhit|facebot|twitterbot|linkedinbot|slackbot|whatsapp|telegrambot|discordbot|embedly|pinterest|gptbot|chatgpt|oai-searchbot|claudebot|anthropic|perplexity|ccbot|bytespider|amazonbot|cohere|youbot|lighthouse|pagespeed|headlesschrome/i

export const SEO_BRAND = 'BitcoinListings'
const nf = new Intl.NumberFormat('en-US')
export const fmtN = (n: number) => nf.format(n)

export function isListable(d: SearchDoc): boolean {
  return d.siteStatus !== 'dead' && !isAdultDoc(d)
}

export const LISTABLE: SearchDoc[] = DOCS.filter(isListable)

/** Shop page indexing guard (spec 3.3 / 6). */
export function shopIndexable(d: SearchDoc): boolean {
  if (!isListable(d)) return false
  const hasText = !!((d.sells || '').trim() || (d.description || '').trim())
  const hasProducts = Number((d as { catCount?: string | number }).catCount || 0) > 0
  return hasText || hasProducts
}

export function payPhrase(status?: string | null): string {
  if (status === 'PASS_BOTH') return 'Lightning and on-chain'
  if (status === 'PASS_LN') return 'Lightning'
  if (status === 'PASS_ONCHAIN') return 'on-chain'
  return ''
}

export function trimAt(s: string, n: number): string {
  const t = (s || '').replace(/\s+/g, ' ').trim()
  if (t.length <= n) return t
  const cut = t.slice(0, n)
  const sp = cut.lastIndexOf(' ')
  return (sp > n * 0.6 ? cut.slice(0, sp) : cut).replace(/[\s,;:–—-]+$/, '')
}

function sentence(s: string): string {
  const t = s.trim()
  return /[.!?]$/.test(t) ? t : t + '.'
}

export function normCategory(c?: string | null): string {
  const t = (c || '').trim()
  if (!t) return ''
  return t.replace(/\b([a-z])/g, m => m.toUpperCase())
}

// ---------- counts ----------
export type SiteStats = { shops: number; lightning: number; onchain: number; countries: number; products: number }
let statsCache: SiteStats | null = null
let statsAt = 0

/** Listable shops, Lightning shops, and products from the product index (adult and dead shops left out). */
export async function siteStats(): Promise<SiteStats> {
  if (statsCache && Date.now() - statsAt < 600_000) return statsCache
  let products = 0
  for (const d of LISTABLE) products += COUNTS[d.id] || 0
  const lightning = LISTABLE.filter(d => acceptsLightning(getVet(d.id)?.status)).length
  const onchain = LISTABLE.filter(d => { const s = getVet(d.id)?.status; return s === 'PASS_ONCHAIN' || s === 'PASS_BOTH' }).length
  const countries = new Set(LISTABLE.map(d => d.country?.code).filter(c => c && c !== 'WW' && c !== 'EU')).size
  statsCache = { shops: LISTABLE.length, lightning, onchain, countries, products }
  statsAt = Date.now()
  return statsCache
}

export function kilo(n: number): string {
  if (n >= 1000) return Math.round(n / 1000) + 'K'
  return String(n)
}

// ---------- query state ----------
/** True when the URL carries search/filter/sort/page state (q, category, country, payment, page...). */
export function hasQueryState(sp?: Record<string, string | string[] | undefined> | null): boolean {
  if (!sp) return false
  return Object.keys(sp).some(k => !/^(utm_|ref$|fbclid$|gclid$|msclkid$|aff|sid$|_)/i.test(k) && sp[k] !== undefined && sp[k] !== '')
}

export const NOINDEX_FOLLOW = { index: false, follow: true } as const

// ---------- shop ----------
/** Exact unique product URLs per shop (tools/build_seo_counts.py). The index sample on the doc and meta.json `count` are not exact. */
const COUNTS = (seoCounts as unknown as { shops: Record<string, number> }).shops
export function shopProductCount(d: SearchDoc): number {
  return COUNTS[d.id] || 0
}

export function shipsPhrase(d: SearchDoc): string {
  const s = d.ship
  if (!s) return ''
  if (s.l === 'worldwide' || s.w) return 'Ships worldwide.'
  if (s.l === 'digital') return ''
  const n = (s.c || []).length
  if (s.l === 'country' && n > 0) return n === 1 ? 'Ships to 1 country.' : `Ships to ${n} countries.`
  return ''
}

export function shopTitle(d: SearchDoc): string {
  const name = d.name.trim()
  const pay = payPhrase(getVet(d.id)?.status)
  const t = pay ? `${name} accepts Bitcoin (${pay})` : `${name} – shop that takes Bitcoin`
  return t.length > 66 ? (pay ? `${trimAt(name, 30)} accepts Bitcoin (${pay})` : t) : t
}

export function shopDescription(d: SearchDoc): string {
  const name = d.name.trim()
  const pay = payPhrase(getVet(d.id)?.status)
  const sells = trimAt(((d.sells || d.description || '') as string), 90)
  const parts: string[] = []
  parts.push(pay ? `${name} accepts Bitcoin via ${pay}.` : `${name} takes Bitcoin.`)
  if (sells) parts.push(sentence(sells))
  const cn = d.country?.name
  if (cn && d.country?.code !== 'WW' && d.country?.code !== 'EU') parts.push(`Based in ${cn}.`)
  const sp = shipsPhrase(d)
  if (sp) parts.push(sp)
  const n = shopProductCount(d)
  if (n > 0) parts.push(`${fmtN(n)} products with live prices in sats.`)
  // keep the first parts that fit the budget (never cut a sentence in half)
  let out = ''
  for (const p of parts) {
    const next = out ? out + ' ' + p : p
    if (next.length > 155) { if (!out) out = trimAt(p, 155); continue }
    out = next
  }
  return out
}

/** One data-only line for the shop page, same wording on every shop. */
export function shopAnswerLine(d: SearchDoc, category: string): string {
  const pay = payPhrase(getVet(d.id)?.status)
  const parts: string[] = []
  parts.push(pay ? `Accepts Bitcoin via ${pay}.` : 'Accepts Bitcoin.')
  const cn = d.country?.name
  if (cn && d.country?.code !== 'WW' && d.country?.code !== 'EU') parts.push(`Based in ${cn}.`)
  const sp = shipsPhrase(d)
  if (sp) parts.push(sp)
  const n = shopProductCount(d)
  if (n > 0) parts.push(`${fmtN(n)} products.`)
  void category
  return parts.join(' ')
}

// ---------- country ----------
export const PSEUDO_COUNTRIES = new Set(['WW', 'EU'])

export type CountryGroup = { based: SearchDoc[]; ships: SearchDoc[]; worldwide: number; n: number }
let countryCache: Map<string, CountryGroup> | null = null

export function countryGroups(): Map<string, CountryGroup> {
  if (countryCache) return countryCache
  const m = new Map<string, CountryGroup>()
  const get = (cc: string) => { let g = m.get(cc); if (!g) { g = { based: [], ships: [], worldwide: 0, n: 0 }; m.set(cc, g) } return g }
  let ww = 0
  for (const d of LISTABLE) {
    const home = d.country?.code?.toUpperCase()
    if (home && !PSEUDO_COUNTRIES.has(home)) get(home).based.push(d)
    const s = d.ship
    if (s && (s.l === 'worldwide' || s.w)) ww++
    if (s && (s.l === 'country' || s.l === 'region') && s.c) {
      for (const cc of s.c) {
        const u = cc.toUpperCase()
        if (u === home || PSEUDO_COUNTRIES.has(u)) continue
        get(u).ships.push(d)
      }
    }
  }
  const byName = (a: SearchDoc, b: SearchDoc) => a.name.trim().localeCompare(b.name.trim())
  for (const g of m.values()) { g.based.sort(byName); g.ships.sort(byName); g.worldwide = ww; g.n = g.based.length + g.ships.length }
  countryCache = m
  return m
}

export const COUNTRY_INDEX_MIN = 15
/** Wave 1 country pages (SEO spec 3.7); the rest stay reachable but noindex until Search Console data says otherwise. */
export const COUNTRY_WAVE1 = new Set(['US', 'GB', 'ZA', 'AU', 'DE', 'CA', 'NL', 'FR', 'SE', 'CH', 'IT', 'ES', 'NZ', 'IE', 'MX', 'BR', 'IN'])
export function countryIndexable(cc: string): boolean {
  const u = cc.toUpperCase()
  if (PSEUDO_COUNTRIES.has(u) || !COUNTRY_WAVE1.has(u)) return false
  const g = countryGroups().get(u)
  return !!g && g.n >= COUNTRY_INDEX_MIN
}

// ---------- JSON-LD ----------
export function jsonLd(obj: unknown): string {
  return JSON.stringify(obj).replace(/</g, '\\u003c')
}


const AVAIL: Record<string, string> = {
  in: 'https://schema.org/InStock',
  out: 'https://schema.org/OutOfStock',
  preorder: 'https://schema.org/PreOrder',
}

/** schema.org availability only when the shop itself marked in, out, or preorder. Unknown stays omitted. */
export function schemaAvailability(stock?: string | null): string | undefined {
  if (!stock) return undefined
  return AVAIL[stock]
}

export type ProductLdInput = {
  name: string
  url?: string
  image?: string
  brand?: string
  price?: string
  currency?: string
  stock?: string
  sellerName?: string
  sellerUrl?: string
}

/** Product JSON-LD. Offer.price only with a live ISO amount and currency; availability only when stock is known. */
export function productJsonLd(p: ProductLdInput): Record<string, unknown> {
  const name = (p.name || '').trim()
  const obj: Record<string, unknown> = { '@type': 'Product', name }
  if (p.url) obj.url = p.url
  if (p.image && /^https?:/i.test(p.image)) obj.image = p.image
  if (p.brand) obj.brand = { '@type': 'Brand', name: p.brand }
  const priced = isoSchemaPrice(p.price, p.currency)
  const avail = schemaAvailability(p.stock)
  if (priced || avail) {
    const offer: Record<string, unknown> = { '@type': 'Offer' }
    if (p.url) offer.url = p.url
    if (priced) {
      offer.price = priced.price
      offer.priceCurrency = priced.priceCurrency
    }
    if (avail) offer.availability = avail
    if (p.sellerName) {
      offer.seller = {
        '@type': 'Organization',
        name: p.sellerName,
        ...(p.sellerUrl ? { url: p.sellerUrl } : {}),
      }
    }
    obj.offers = offer
  }
  return obj
}

export function breadcrumbList(origin: string, crumbs: { name: string; path: string }[]): Record<string, unknown> {
  return {
    '@context': 'https://schema.org',
    '@type': 'BreadcrumbList',
    itemListElement: crumbs.map((c, i) => ({
      '@type': 'ListItem',
      position: i + 1,
      name: c.name,
      item: origin + c.path,
    })),
  }
}

// ---------- gift-card provider data (tools/build_seo_gift.py) ----------
import giftSeo from '@/data/giftcards-seo.json'
export type GiftProvider = { shopId: string; name: string; cards: number; lightning: boolean; onchain: boolean }
export type GiftSeoBrand = { name: string; slug: string; category: string; countries: number; maxShopsInCountry: number; shops: { shopId: string; name: string; lightning: boolean; onchain: boolean; countries: number; url: string }[] }
export const GIFT_PROVIDERS = (giftSeo as unknown as { providers: GiftProvider[] }).providers
export const GIFT_BRANDS = (giftSeo as unknown as { brands: Record<string, GiftSeoBrand> }).brands
