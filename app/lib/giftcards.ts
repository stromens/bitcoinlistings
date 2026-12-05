import fs from 'fs'
import path from 'path'
export type { GiftIndexRow, GiftOffer, GiftBrandDetail, GiftMeta, GiftPage } from './giftcards-shared'
export { CATEGORY_I18N } from './giftcards-shared'
import type { GiftBrandDetail, GiftIndexRow, GiftMeta, GiftPage } from './giftcards-shared'
import { applyAffiliate } from '@/lib/affiliates'

const DIR = path.join(process.cwd(), 'data', 'giftcards')

let indexCache: GiftIndexRow[] | null = null
let metaCache: GiftMeta | null = null
const offerCache = new Map<string, GiftBrandDetail[]>()

export function giftDataReady(): boolean {
  try {
    return fs.existsSync(path.join(DIR, 'index.json')) && fs.existsSync(path.join(DIR, 'meta.json'))
  } catch {
    return false
  }
}

export function getGiftMeta(): GiftMeta {
  if (!metaCache) {
    if (!giftDataReady()) {
      return {
        categories: [],
        cardCount: 0,
        brandCount: 0,
        uniqueBrands: 0,
        countsByCategory: {},
        countries: [],
        globalCodes: ['WW', 'ROW'],
        regionalGroups: {},
      }
    }
    metaCache = JSON.parse(fs.readFileSync(path.join(DIR, 'meta.json'), 'utf8'))
  }
  return metaCache as GiftMeta
}

export function getGiftIndex(): GiftIndexRow[] {
  if (!indexCache) {
    if (!giftDataReady()) return []
    indexCache = JSON.parse(fs.readFileSync(path.join(DIR, 'index.json'), 'utf8'))
  }
  return indexCache as GiftIndexRow[]
}

export function globalCodesFor(cc?: string | null): string[] {
  const meta = getGiftMeta()
  const out = [...(meta.globalCodes || ['WW', 'ROW'])]
  const code = (cc || '').toUpperCase()
  if (!code) return out
  const groups = meta.regionalGroups || {}
  for (const [group, members] of Object.entries(groups)) {
    if ((members || []).includes(code)) out.push(group)
  }
  return out
}

export function listGiftCards(opts: {
  q?: string
  category?: string
  country?: string
  payment?: string
  sort?: string
  page?: number
  limit?: number
  includeGlobal?: boolean
  inStockOnly?: boolean
}): GiftPage {
  let list = getGiftIndex()
  const q = (opts.q || '').trim().toLowerCase()
  const category = opts.category || 'all'
  const country = (opts.country || 'all').toUpperCase()
  const payment = opts.payment || 'all'
  const sort = opts.sort || 'popular'
  const includeGlobal = opts.includeGlobal !== false
  const inStockOnly = !!opts.inStockOnly

  if (category && category !== 'all') {
    list = list.filter(r => r.category === category)
  }
  if (payment === 'lightning' || payment === 'onchain') {
    list = list.filter(r => (r.payments || []).includes(payment))
  }
  if (country && country !== 'ALL') {
    const codes = new Set<string>([country])
    if (includeGlobal) {
      for (const g of globalCodesFor(country)) codes.add(g)
    }
    list = list.filter(r => codes.has((r.countryCode || '').toUpperCase()))
  }
  if (q) {
    list = list.filter(r =>
      r.brand.toLowerCase().includes(q) ||
      (r.brandKey || '').includes(q) ||
      (r.country || '').toLowerCase().includes(q)
    )
  }
  // Same rule as products: only rows the shop marked in stock / preorder.
  // Unknown is not treated as in stock. Sold-out tiles are hidden.
  if (inStockOnly) {
    list = list.filter(r => r.stock === 'in' || r.stock === 'preorder')
  }

  const soldOutLast = (a: GiftIndexRow, b: GiftIndexRow) =>
    Number(a.stock === 'out') - Number(b.stock === 'out')

  const copy = list.slice()
  if (sort === 'name') {
    copy.sort((a, b) => soldOutLast(a, b) || a.brand.localeCompare(b.brand) || (a.country || '').localeCompare(b.country || ''))
  } else if (sort === 'price-asc' || sort === 'price-desc') {
    const dir = sort === 'price-asc' ? 1 : -1
    copy.sort((a, b) => {
      const so = soldOutLast(a, b)
      if (so) return so
      if (a.priceMin == null && b.priceMin == null) return a.brand.localeCompare(b.brand)
      if (a.priceMin == null) return 1
      if (b.priceMin == null) return -1
      const d = (a.priceMin - b.priceMin) * dir
      return d || a.brand.localeCompare(b.brand)
    })
  } else if (sort === 'new') {
    copy.sort((a, b) => soldOutLast(a, b) || (b.seq || 0) - (a.seq || 0))
  } else {
    copy.sort((a, b) => soldOutLast(a, b) || (b.shopCount || 0) - (a.shopCount || 0) || a.brand.localeCompare(b.brand))
  }

  const total = copy.length
  const page = Math.max(1, opts.page || 1)
  const limit = Math.min(60, Math.max(1, opts.limit || 40))
  const start = (page - 1) * limit
  return { items: copy.slice(start, start + limit), total, page, limit, hasMore: start + limit < total }
}

export function getGiftOffers(id: string): GiftBrandDetail | null {
  if (!id) return null
  const cc = (id.split('--').pop() || 'XX').toUpperCase()
  const safe = cc.replace(/[^A-Z0-9]/g, '') || 'XX'
  if (!offerCache.has(safe)) {
    const f = path.join(DIR, 'offers', `${safe}.json`)
    if (!fs.existsSync(f)) return null
    offerCache.set(safe, JSON.parse(fs.readFileSync(f, 'utf8')))
  }
  return (offerCache.get(safe) || []).find(r => r.id === id) || null
}

export function withAffiliateOffers(row: GiftBrandDetail): GiftBrandDetail {
  return {
    ...row,
    offers: (row.offers || []).map(o => ({
      ...o,
      shopUrl: applyAffiliate(o.shopUrl || '', o.shopId, 'shop'),
      productUrl: applyAffiliate(o.productUrl || '', o.shopId, 'product'),
    })),
  }
}
