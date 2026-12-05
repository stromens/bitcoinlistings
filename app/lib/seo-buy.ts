/** /buy and /lightning data (tools/build_seo_buy.py). Adult, vape and CBD are never in it. */
import fs from 'fs'
import path from 'path'
import seoBuy from '@/data/seo-buy.json'
import { getDoc } from '@/lib/listings'
import { toPublic, type PublicProduct } from '@/lib/products'

export type BuySample = { shop: string; title: string; path: string; img: string; price: string; cur: string; stock: string }
export type BuyPage = {
  slug: string; title: string; kind: 'node' | 'tag' | 'brand'; indexable: boolean
  shops: { id: string; n: number }[]; shopCount: number; lightning: number; products: number
  countries: string[]; sample: BuySample[]
}
type Data = { pages: Record<string, BuyPage>; lightning: { shops: number; products: number; top: { id: string; n: number }[]; sample: BuySample[] } }
const DATA = seoBuy as unknown as Data

export const BUY_ORDER = ['clothing', 'electronics', 'phones', 'computers-laptops', 'groceries', 'wine', 'watches', 'travel', 'vpn', 'web-hosting', 'domains', 'bitcoin-hardware', 'coffee-tea', 'furniture']
export const BUY_GROUPS = [
  ['electronics', 'phones', 'computers-laptops', 'bitcoin-hardware'],
  ['clothing', 'watches'],
  ['groceries', 'wine', 'coffee-tea'],
  ['vpn', 'web-hosting', 'domains'],
]
export const BUY_BRANDS: string[] = (DATA as Data & { brands?: string[] }).brands
  || Object.keys(DATA.pages).filter(s => DATA.pages[s]?.kind === 'brand')

export function buyPage(slug: string): BuyPage | null { return DATA.pages[slug] || null }
export function buyPages(onlyIndexable = false): BuyPage[] {
  const slugs = [...BUY_ORDER, ...BUY_BRANDS.filter(s => !BUY_ORDER.includes(s))]
  return slugs.map(s => DATA.pages[s]).filter((p): p is BuyPage => !!p && p.shopCount > 0 && (!onlyIndexable || p.indexable))
}
export function buyBrandPages(onlyIndexable = false): BuyPage[] {
  return BUY_BRANDS.map(s => DATA.pages[s]).filter((p): p is BuyPage => !!p && p.kind === 'brand' && p.shopCount > 0 && (!onlyIndexable || p.indexable))
}
export function buyCategoryPages(onlyIndexable = false): BuyPage[] {
  return BUY_ORDER.map(s => DATA.pages[s]).filter((p): p is BuyPage => !!p && p.kind !== 'brand' && p.shopCount > 0 && (!onlyIndexable || p.indexable))
}
export const LIGHTNING = DATA.lightning

export function sampleProducts(sample: BuySample[]): PublicProduct[] {
  const out: PublicProduct[] = []
  for (const s of sample) {
    const d = getDoc(s.shop)
    if (!d) continue
    out.push(toPublic(d, { title: s.title, path: s.path, img: s.img, price: s.price, currency: s.cur, stock: s.stock }))
  }
  return out
}

export const BUY_PAGE_SIZE = 40

const brandCache = new Map<string, BuySample[]>()

/** All matching products for a brand page (from tools/build_seo_buy.py). */
export function brandProducts(slug: string): BuySample[] {
  if (!/^[a-z0-9-]+$/.test(slug)) return []
  const hit = brandCache.get(slug)
  if (hit) return hit
  const fp = path.join(process.cwd(), 'public', 'ps', 'b', slug + '.json')
  if (!fs.existsSync(fp)) {
    const page = DATA.pages[slug]
    const sample = page?.sample || []
    brandCache.set(slug, sample)
    return sample
  }
  const rows = JSON.parse(fs.readFileSync(fp, 'utf8')) as BuySample[]
  brandCache.set(slug, rows)
  return rows
}

export function brandCatalogPage(slug: string, page = 1, limit = BUY_PAGE_SIZE): { items: BuySample[]; total: number; page: number; limit: number; hasMore: boolean } {
  const all = brandProducts(slug)
  const lim = Math.min(100, Math.max(1, limit || BUY_PAGE_SIZE))
  const pg = Math.max(1, page || 1)
  const start = (pg - 1) * lim
  return { items: all.slice(start, start + lim), total: all.length, page: pg, limit: lim, hasMore: start + lim < all.length }
}
