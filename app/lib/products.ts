import { DOCS, outboundProductUrl, bigImg, thumbUrl } from '@/lib/listings'
import { getVet } from '@/lib/vet'
import type { SearchDoc } from '@/lib/search/engine'
import { searchCatalog, countProductsForRegion, withStore, searchShopAcrossStores } from '@/lib/search/product-store'
import { browseHourSeed, browseHourSeed as featuredHourSeed } from '@/lib/search/browse-order'
import featuredFile from '@/data/featured-pool.json'
import { isAdultDoc } from '@/lib/adult'
import { shipState } from '@/lib/shipto'
import { shipTier, isInRegion, isEuroRegionVisitor } from '@/lib/visitor-ship'

export { browseHourSeed, featuredHourSeed }

export type PublicProduct = {
  title: string
  url: string
  path: string
  img: string
  imgFallback: string
  price: string
  currency: string
  priceCheckedAt?: string
  catalogSrc?: string
  stock?: string
  shop: {
    id: string
    name: string
    fav?: string
    vetStatus: string | null
    country: SearchDoc['country']
    category?: string | null
    shipsTo?: string
    createdAt?: string
    shipMatch?: { level: 'country' | 'region' | 'worldwide' | 'home' | 'domestic' | 'digital' | 'unknown'; region?: string; online?: boolean; service?: boolean; cc?: string }
  }
  node?: number
}

export function catalogItems(d: SearchDoc, { productsOnly = true, withUrl = true } = {}) {
  const start = productsOnly ? (d.catn || 0) : 0
  const out: { i: number; title: string; path: string; img: string; price: string; currency: string; stock: string; node: number }[] = []
  const cat = d.cat || []
  for (let i = start; i < cat.length; i++) {
    const path = (d.catp && d.catp[i]) || ''
    if (withUrl && !path) continue
    const suffix = (d.cati && d.cati[i]) || ''
    out.push({
      i,
      title: cat[i],
      path,
      img: suffix ? (d.imgp || '') + suffix : '',
      price: (d.catPrice && d.catPrice[i]) || '',
      currency: (d.catCur && d.catCur[i]) || '',
      stock: (d.catStock && d.catStock[i]) || '',
      node: d.catc && d.catc[i] != null && d.catc[i] >= 0 ? d.catc[i] % 100 : -1,
    })
  }
  return out
}

export function toPublic(d: SearchDoc, it: { title: string; path: string; img: string; price: string; currency: string; stock?: string; node?: number }): PublicProduct {
  const [img, imgFallback] = bigImg(it.img)
  const vet = getVet(d.id)
  return {
    title: it.title,
    url: outboundProductUrl(d, it.path),
    path: it.path || '',
    img: img || thumbUrl(it.img),
    imgFallback,
    price: it.price,
    currency: it.currency,
    stock: it.stock || '',
    priceCheckedAt: d.priceCheckedAt,
    catalogSrc: d.catalogSrc,
    node: it.node,
    shop: {
      id: d.id,
      name: d.name.trim(),
      fav: d.fav,
      vetStatus: vet?.status || null,
      country: d.country,
      category: d.category,
      shipsTo: d.shipsTo,
      createdAt: d.createdAt,
    },
  }
}

function mulberry32(seed: number): () => number {
  let a = seed >>> 0
  return () => {
    a = (a + 0x6D2B79F5) | 0
    let t = Math.imul(a ^ (a >>> 15), 1 | a)
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

function shuffled<T>(items: T[], rand: () => number): T[] {
  const out = items.slice()
  for (let i = out.length - 1; i > 0; i--) {
    const j = Math.floor(rand() * (i + 1))
    const tmp = out[i]
    out[i] = out[j]
    out[j] = tmp
  }
  return out
}

type PoolItem = { title: string; path: string; img: string; price: string; currency: string; stock: string; shopId: string; cat?: string; score?: number }
const FEATURED_POOL: PoolItem[] = ((featuredFile as { items?: PoolItem[] }).items) || []
const POOL_BY_SHOP: Map<string, PoolItem[]> = (() => {
  const m = new Map<string, PoolItem[]>()
  for (const it of FEATURED_POOL) {
    const arr = m.get(it.shopId) || []
    arr.push(it)
    m.set(it.shopId, arr)
  }
  return m
})()

/** UTC day number, so the homepage mix rotates once a day without a deploy. */
export function featuredDaySeed(now = Date.now()): number {
  return Math.floor(now / 86_400_000)
}

/**
 * A mix of broadly appealing, in-range, photographed products from different
 * shops. The candidate pool is scored at index-build time (tools/featured_mix.py).
 * This function only rotates that pool once per UTC day: at most 2 items per
 * appeal category and 1 per shop (2 if the pool is too thin to fill the row).
 */
export function featuredProducts(limit = 16, seed = featuredDaySeed(), visitorCC = ''): PublicProduct[] {
  const rand = mulberry32(seed >>> 0)
  const byId = new Map(DOCS.filter(d => !isAdultDoc(d)).map(d => [d.id, d]))
  let eligible = FEATURED_POOL.filter(it => it.img && it.path && it.stock !== 'out' && byId.has(it.shopId))
  // Visitor country (same rules as browse/search): drop pool items whose shop is known not to ship there.
  // EU visitors: only EU-based shops (recorded shop country) when that leaves at least `limit` items; otherwise
  // EU-based shops first (known-yes, then unknown-ships), others after. Daily rotation and diversity caps unchanged.
  const vcc = (visitorCC || '').toUpperCase()
  let tierOf: ((it: PoolItem) => number) | null = null
  if (/^[A-Z]{2}$/.test(vcc)) {
    const shopCC = (it: PoolItem) => byId.get(it.shopId)?.country?.code
    eligible = eligible.filter(it => shipState(it.shopId, vcc) !== 'no')
    if (isEuroRegionVisitor(vcc)) {
      const eu = eligible.filter(it => isInRegion(shopCC(it)))
      if (eu.length >= limit) eligible = eu
    }
    tierOf = it => shipTier(vcc, shipState(it.shopId, vcc), shopCC(it))
  }
  const byCat = new Map<string, PoolItem[]>()
  for (const it of eligible) {
    const cat = (it.cat || 'other').toLowerCase()
    const arr = byCat.get(cat) || []
    arr.push(it)
    byCat.set(cat, arr)
  }
  // Pool is already quality-scored. Shuffle categories and items each UTC day
  // so the row rotates, then round-robin so no bucket fills the mix.
  const cats = shuffled([...byCat.keys()], rand)
  const queues = cats.map(c => {
    const q = shuffled(byCat.get(c) || [], rand)
    if (!tierOf) return q
    const t = tierOf
    return q.map((it, i) => ({ it, i })).sort((a, b) => t(a.it) - t(b.it) || a.i - b.i).map(x => x.it)
  })
  const picked: PublicProduct[] = []
  const usedCats = new Map<string, number>()
  const usedShops = new Map<string, number>()
  const MAX_PER_CAT = 2
  const tryPick = (maxPerShop: number) => {
    let added = true
    while (picked.length < limit && added) {
      added = false
      for (let i = 0; i < queues.length; i++) {
        if (picked.length >= limit) break
        const cat = cats[i]
        if ((usedCats.get(cat) || 0) >= MAX_PER_CAT) continue
        const q = queues[i]
        const idx = q.findIndex(it => (usedShops.get(it.shopId) || 0) < maxPerShop)
        if (idx < 0) continue
        const it = q.splice(idx, 1)[0]
        const d = byId.get(it.shopId)
        if (!d) continue
        usedCats.set(cat, (usedCats.get(cat) || 0) + 1)
        usedShops.set(it.shopId, (usedShops.get(it.shopId) || 0) + 1)
        picked.push(toPublic(d, it))
        added = true
      }
    }
  }
  tryPick(1)
  if (picked.length < limit) tryPick(2)
  return picked.slice(0, limit)
}

/** Browse grid: a few real products from many shops, photos first. Kept for compact seeds. */
export function browseProducts(limit = 80): PublicProduct[] {
  const out: PublicProduct[] = []
  for (const d of DOCS) {
    if (out.length >= limit) break
    if (isAdultDoc(d)) continue
    const items = (POOL_BY_SHOP.get(d.id) || []).filter(it => it.path)
    const preferred = [...items.filter(it => it.img && it.price), ...items.filter(it => it.img), ...items]
    let n = 0
    for (const it of preferred) {
      if (n >= 2) break
      out.push(toPublic(d, it))
      n++
      if (out.length >= limit) break
    }
  }
  return out
}

export function shopProducts(d: SearchDoc): PublicProduct[] {
  return catalogItems(d).map(it => toPublic(d, it))
}

export type CatalogQuery = {
  q?: string
  country?: string
  payment?: string
  category?: string
  ships?: string
  shipu?: string   // '0' = hide shops with unknown shipping (default: include)
  sort?: string
  min?: string
  max?: string
  inStockOnly?: boolean
  rates?: Record<string, number> | null
  page?: number
  limit?: number
  shopId?: string
  seed?: number
  lang?: string   // detected visitor language: only picks the meaning of a word that differs between languages
  store?: 'products' | 'esim'   // 'esim' = eSIM data plans (/esims); default = main product search
  facets?: Map<string, Set<string>>   // f_<facet>=slug[,slug] selections
  units?: 'metric' | 'imperial'       // display system for unit-switchable facets
  withFacets?: boolean                // compute facet views for the result set
}

export type CatalogPage = {
  products: PublicProduct[]
  total: number
  page: number
  limit: number
  hasMore: boolean
  seed?: number
  timing?: Record<string, number>
  facets?: import('@/lib/search/product-facets').SearchFacet[]
  facetActive?: { k: string; slug: string; label: string }[]
}

/** Full-catalog (or search) product listing with region, payment, sort and pagination. */
export async function listCatalogProducts(opts: CatalogQuery = {}): Promise<CatalogPage> {
  if (opts.store === 'esim') return withStore('es', () => searchCatalog(opts))
  // one shop's catalog: its eSIM plans are listed after its other products (shop pages keep everything)
  if (opts.shopId) return searchShopAcrossStores({ ...opts, shopId: opts.shopId })
  return searchCatalog(opts)
}

/** How many catalog products (with a product URL) match a ships-to region. */
export async function countCatalogByRegion(region: string): Promise<number> {
  return countProductsForRegion(region)
}

