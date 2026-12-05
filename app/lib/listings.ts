// TEST SITE data layer: read-only snapshot of the live listings + crawled search data.
// No database connection is used on the test deployment, so nothing in production can change.
import indexData from '@/data/search-index.json'
import countriesUsed from '@/data/countries-used.json'
import excludedIds from '@/data/excluded-ids.json'
import { SearchIndex, SearchDoc } from '@/lib/search/engine'
import { normalizePayment, getVet, canonicalCategory, acceptsLightning, acceptsOnchain } from '@/lib/vet'
import { apiProductMoney } from '@/lib/api-product'
import { idFromShopParam, shopPath, shopSlug } from '@/lib/shop-slug'
import { applyAffiliate, shopVisitUrl } from '@/lib/affiliates'
import { canonCategoryParam } from '@/lib/categories'

// Hide list is applied again at request time so a shop added to excluded_ids
// during a long index build cannot stay visible if a stale index is deployed
// (BodyKits, 3 Dec 2026). Product search already drops shops missing from DOCS.
const EXCLUDED = new Set(excludedIds as string[])
export const DOCS: SearchDoc[] = ((indexData as any).docs as SearchDoc[]).filter(d => !EXCLUDED.has(d.id))
export const INDEX_META = { builtAt: (indexData as any).builtAt as string, snapshotAt: (indexData as any).snapshotAt as string }
export const COUNTRIES = countriesUsed as { id: string; name: string; code: string; flagUrl: string }[]

let _index: SearchIndex | null = null
// Deploy-time snapshot of the shop index postings (search-build/build-search-snapshot.ts -> public/ps/shopidx.v8),
// stamped with the docs it was built from. Used only when the stamp matches; otherwise the index is built here.
export const INDEX_STAMP = `${(indexData as any).builtAt}|${DOCS.length}`
type ShopSnap = { v: number; stamp: string; postings: import('@/lib/search/engine').CompactPostings; suggestTerms?: { term: string; label: string; df: number }[] }
async function loadShopSnapshot(): Promise<ShopSnap | null> {
  const [{ default: fs }, { default: path }, { default: v8 }] = await Promise.all([import('fs'), import('path'), import('v8')])
  let buf: Buffer | null = null
  const fp = path.join(process.cwd(), 'public', 'ps', 'shopidx.v8')
  if (fs.existsSync(fp)) buf = fs.readFileSync(fp)
  else if (process.env.VERCEL_URL) {
    const r = await fetch(`https://${process.env.VERCEL_URL}/ps/shopidx.v8`, { cache: 'no-store' })
    if (r.ok) buf = Buffer.from(await r.arrayBuffer())
  }
  if (!buf) return null
  const snap = v8.deserialize(buf) as ShopSnap
  return snap && snap.v === 2 && snap.stamp === INDEX_STAMP && snap.postings?.rows instanceof Int32Array ? snap : null
}
let _snapP: Promise<void> | null = null
/** Async twin of getIndex(): on a cold start, try the deploy-time snapshot first (fast), then fall back. */
export async function ensureIndex(): Promise<SearchIndex> {
  if (_index) return _index
  if (!_snapP) _snapP = loadShopSnapshot().then(snap => { if (snap && !_index) _index = setupIndex(new SearchIndex(DOCS, snap)) }).catch(() => {})
  await _snapP
  return getIndex()
}
function setupIndex(ix: SearchIndex): SearchIndex {
  ix.taxo = (indexData as any).taxo || []
  ix.taxoLabel = (indexData as any).taxoLabel || []
  ix.broad = (indexData as any).broad || {}
  ix.broadGeneric = new Set((indexData as any).broadGeneric || [])
  ix.broadLead = (indexData as any).broadLead || {}
  ix.hero = (indexData as any).hero || {}
  return ix
}
export function getIndex() {
  if (!_index) {
    _index = new SearchIndex(DOCS)
    _index.taxo = (indexData as any).taxo || []
    _index.taxoLabel = (indexData as any).taxoLabel || []
    _index.broad = (indexData as any).broad || {}
    _index.broadGeneric = new Set((indexData as any).broadGeneric || [])
    _index.broadLead = (indexData as any).broadLead || {}
    _index.hero = (indexData as any).hero || {}
  }
  return _index
}

export function makeFilter(country: string, lightning: string, category: string, payment?: string) {
  const pay = normalizePayment(payment, lightning)
  category = canonCategoryParam(category)
  return (d: SearchDoc) => {
    if (country !== 'all') {
      if (country === 'none') { if (d.country) return false }
      else if (!d.country || d.country.id !== country) return false
    }
    if (category !== 'all' && (d.category || '').toLowerCase() !== category.toLowerCase()) return false
    if (pay === 'lightning') return acceptsLightning(getVet(d.id)?.status)
    if (pay === 'onchain') return acceptsOnchain(getVet(d.id)?.status)
    if (pay === 'legacy-yes') return d.lightningAccepted === true
    if (pay === 'legacy-no') return d.lightningAccepted === false
    return true
  }
}

const PREFIXES: string[] = (indexData as any).prefixes || []
/** Turn a stored (prefix-coded, relative) catalog path into the real absolute URL from the crawl. '' if none.
 *  This is the shop's own URL (for live-price fetches and similar). Use outboundProductUrl() for links people click. */
export function productUrl(d: SearchDoc, path: string): string {
  if (!path) return ''
  const m = /^(\d)(.*)$/.exec(path)
  const p = m ? PREFIXES[+m[1]] + m[2] : path
  if (/^https?:\/\//.test(p)) return p
  if (!d.base) return ''
  return d.base.replace(/\/$/, '') + (p.startsWith('/') ? p : '/' + p)
}
/** User-facing product URL, with a confirmed affiliate param or wrapper when one is configured. */
export function outboundProductUrl(d: SearchDoc, path: string): string {
  const raw = productUrl(d, path)
  if (!raw) return ''
  return applyAffiliate(raw, d.id, 'product', d.website || '', d.base || '')
}
/** Small thumbnail URL straight from the shop's own CDN (never re-hosted). Shopify CDN resizes with ?width=. */
export function thumbUrl(img: string): string {
  if (!img) return ''
  if (img.includes('cdn.shopify.com') || img.includes('/cdn/shop/')) return img + (img.includes('?') ? '&' : '?') + 'width=200'
  return img
}
/** Larger photo for the product grid, still straight from the shop's own CDN.
 *  Shopify: ?width=600. WordPress/Woo: the original upload (strip the -300x300 size suffix); Jetpack CDN: w=600.
 *  Returns [big, fallback] - the fallback is the stored small image, used if the big one fails. */
export function bigImg(img: string): [string, string] {
  if (!img) return ['', '']
  if (img.includes('cdn.shopify.com') || img.includes('/cdn/shop/')) return [img + (img.includes('?') ? '&' : '?') + 'width=600', thumbUrl(img)]
  if (/^https:\/\/i\d\.wp\.com\//.test(img)) return [img.replace(/([?&])resize=[^&]*/, '$1w=600'), img]
  const m = /^(.*\/wp-content\/uploads\/.*)-\d{2,4}x\d{2,4}(\.(?:jpe?g|png|webp|gif))$/i.exec(img)
  if (m) return [m[1] + m[2], img]
  return [img, '']
}
export function productLinks(
  d: SearchDoc,
  items: { title: string; path: string; img?: string; price?: string; currency?: string; stock?: string }[],
  rates?: Record<string, number> | null,
) {
  return items.map(it => {
    let price = it.price || ''
    let currency = it.currency || ''
    let stock = it.stock || ''
    if (!price && !currency && !stock) {
      const cat = d.cat || []
      const catp = d.catp || []
      let i = it.path ? catp.indexOf(it.path) : -1
      if (i < 0 && it.title) i = cat.indexOf(it.title)
      if (i >= 0) {
        price = (d.catPrice && d.catPrice[i]) || ''
        currency = (d.catCur && d.catCur[i]) || ''
        stock = (d.catStock && d.catStock[i]) || ''
      }
    }
    const money = apiProductMoney(price, currency, stock, d.priceCheckedAt, rates)
    return { title: it.title, url: outboundProductUrl(d, it.path), img: thumbUrl(it.img || ''), ...money }
  })
}

export function publicBusiness(d: SearchDoc) {
  const vet = getVet(d.id)
  const slug = shopSlug(d.id)
  return {
    id: d.id, slug, url: shopPath(d.id), name: d.name, countryId: d.country?.id || null, lightningAccepted: d.lightningAccepted, website: shopVisitUrl(d) || d.website,
    description: d.description, category: d.category, status: 'approved', createdAt: d.createdAt, country: d.country || null,
    sells: d.sells, tags: d.tags, siteStatus: d.siteStatus, fav: d.fav, shipsTo: d.shipsTo || '',
    vetStatus: vet?.status || null,
    checkedAt: vet?.checked_at || null,
  }
}

export function getDoc(id: string): SearchDoc | undefined {
  return DOCS.find(d => d.id === id)
}

/** Look up a shop by its id or by its public slug. */
export function getDocByRef(ref: string): SearchDoc | undefined {
  const direct = getDoc(ref)
  if (direct) return direct
  const id = idFromShopParam(ref)
  return id ? getDoc(id) : undefined
}

export function directoryStats() {
  let lightning = 0
  let onchain = 0
  let passed = 0
  for (const d of DOCS) {
    const s = getVet(d.id)?.status
    const ln = acceptsLightning(s)
    const oc = acceptsOnchain(s)
    if (ln) lightning++
    if (oc) onchain++
    if (ln || oc) passed++
  }
  return {
    total: DOCS.length,
    lightning,
    onchain,
    unverified: DOCS.length - passed,
  }
}

/** Shops added in rolling windows, counted from each live shop's createdAt. Undated shops are omitted from the period counts. */
export function shopsAddedStats(now = Date.now()) {
  const MS = { hours24: 24 * 3600_000, days7: 7 * 86400_000, days30: 30 * 86400_000, days365: 365 * 86400_000 }
  let dated = 0
  let undated = 0
  let hours24 = 0
  let days7 = 0
  let days30 = 0
  let days365 = 0
  for (const d of DOCS) {
    const t = Date.parse(d.createdAt || '')
    if (!d.createdAt || Number.isNaN(t)) {
      undated++
      continue
    }
    dated++
    const age = now - t
    if (age <= MS.hours24) hours24++
    if (age <= MS.days7) days7++
    if (age <= MS.days30) days30++
    if (age <= MS.days365) days365++
  }
  return {
    hours24,
    days7,
    days30,
    days365,
    allTime: DOCS.length,
    dated,
    undated,
    computedAt: new Date(now).toISOString(),
  }
}

export function categoryCounts(): { name: string; count: number }[] {
  const counts = new Map<string, number>()
  for (const d of DOCS) {
    const name = canonicalCategory(d.category)
    counts.set(name, (counts.get(name) || 0) + 1)
  }
  return [...counts.entries()]
    .map(([name, count]) => ({ name, count }))
    .sort((a, b) => b.count - a.count || a.name.localeCompare(b.name))
}
