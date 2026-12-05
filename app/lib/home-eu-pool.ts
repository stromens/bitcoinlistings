import featuredFile from '@/data/featured-pool.json'
import { DOCS } from '@/lib/listings'
import { toPublic, featuredDaySeed, type PublicProduct } from '@/lib/products'
import { isAdultDoc } from '@/lib/adult'
import { shipState } from '@/lib/shipto'
import { isInRegion, shipTier } from '@/lib/visitor-ship'
import { HOME_EXCLUDE } from '@/lib/home-mockup'
import { productFamily, isCollageItem, homeRowFitsDept } from '@/lib/home-row-quality'

/** Homepage "Top picks" EU refill (the maintainer): for EU27+CH/NO/IS/LI visitors, a row with fewer than 4 in-region items is topped up
 *  only from the quality-scored featured pool (tools/featured_mix.py: good image, clean title, known stock, exclusions)
 *  plus its EU reserve ("euItems", same quality rules), matched to the row's department by the pool's own bucket.
 *  Never from the raw department. */

type PoolItem = { title: string; path: string; img: string; price: string; currency: string; stock: string; shopId: string; cat?: string; score?: number }
const FILE = featuredFile as { items?: PoolItem[]; euItems?: PoolItem[] }
const POOL: PoolItem[] = [...(FILE.items || []), ...(FILE.euItems || [])]

/** Pool buckets that belong to a homepage row's department. Rows not listed get no pool refill. */
export const ROW_POOL_BUCKETS: Record<string, string[]> = {
  tech: ['phones', 'laptops', 'headphones'],
  fashion: ['fashion', 'sneakers'],
  jewelry: ['watches'],
}

const EXCLUDE_SHOP = /prop money|guns?\b|ammo|peptide|research/i

/** Misfiled / not-the-product / junk titles seen in pool candidates for the Tech, Fashion and Jewelry rows
 *  (airbrush and VR "headsets", in-ear-monitor receivers and earphone mics, protection plans / AppleCare,
 *  costumes, baby cots and high chairs, generic one-word titles, used/refurbished units). */
const REFILL_EXCLUDE = new RegExp([
  '\\bheadset\\s+0[.,]\\d+\\s*mm\\b', '\\bairbrush\\b', '\\bufc\\s+headset\\b', '\\b(vr2?|psvr2?|quest\\s*\\d)\\b.*\\bheadset\\b',
  '\\bin-?ear\\s+monitor\\w*', '\\bprij[ií]ma\\w*', '\\bearphone\\s+microphone\\b',
  '\\bapple\\s*care\\b', '\\bprotection\\s+plan\\b', '\\bcare\\s+apple\\b', '^care\\b',
  '\\bgreat\\s+pretenders\\b', '\\bsnuzpod\\w*', '\\btripp\\s+trapp\\b', '\\bhranilica\\b', '\\bkreveti\\w*', '\\bkolijevka\\b',
  '\\bused\\b', '\\brefurbished\\b', '\\brabljen\\w*',
  '^(hoodie|t-?shirt|sweatshirt|shirt|jacket|pants|sneakers?)$',
  '^t-?shirt\\s+(frauen|m[aä]nner|damen|herren|female|male|women|men|unisex)$',
].join('|'), 'i')

function mulberry32(seed: number): () => number {
  let a = seed >>> 0
  return () => {
    a = (a + 0x6D2B79F5) | 0
    let t = Math.imul(a ^ (a >>> 15), 1 | a)
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

const normTitle = (s: string) => s.replace(/\s+/g, ' ').trim().toLowerCase()

/** In-region (EU27+CH/NO/IS/LI) pool products for a homepage row, shipping-eligible for `shipCC` (known-no dropped), known-yes before
 *  unknown, daily-rotated within each tier, at most `maxPerShop` per shop (counting `row`). Appended after `row`. */
export function euPoolRefill(dept: string, row: PublicProduct[], shipCC: string, opts: { target?: number; maxPerShop?: number; seed?: number } = {}): PublicProduct[] {
  const buckets = ROW_POOL_BUCKETS[dept]
  const target = opts.target ?? 8
  if (!buckets || !shipCC || row.length >= target) return row
  const maxPerShop = opts.maxPerShop ?? 2
  const byId = new Map(DOCS.filter(d => !isAdultDoc(d)).map(d => [d.id, d]))
  const used = new Set(row.map(p => p.url || normTitle(p.title)))
  const usedTitles = new Set(row.map(p => normTitle(p.title)))
  const usedFamilies = new Set(row.map(p => productFamily(p.title)))
  const perShop = new Map<string, number>()
  for (const p of row) perShop.set(p.shop.id, (perShop.get(p.shop.id) || 0) + 1)
  const seen = new Set<string>()
  const cands: { p: PublicProduct; t: number }[] = []
  for (const it of POOL) {
    if (!buckets.includes((it.cat || '').toLowerCase())) continue
    if (!it.img || !it.path || it.stock === 'out' || it.stock === 'preorder') continue
    const key = it.shopId + '|' + it.path
    if (seen.has(key)) continue
    seen.add(key)
    const d = byId.get(it.shopId)
    if (!d) continue
    if (!isInRegion(d.country?.code)) continue
    if (HOME_EXCLUDE.test(it.title) || REFILL_EXCLUDE.test(it.title.trim()) || EXCLUDE_SHOP.test(d.name) || isCollageItem(it) || !homeRowFitsDept(dept, it.title)) continue
    const st = shipState(it.shopId, shipCC)
    if (st === 'no') continue
    const p = toPublic(d, it)
    if (!p.url) continue
    if (used.has(p.url) || usedTitles.has(normTitle(p.title))) continue
    if (isCollageItem(p) || usedFamilies.has(productFamily(p.title))) continue
    cands.push({ p, t: shipTier(shipCC, st, d.country?.code) })
  }
  // daily rotation inside each ship tier (known-yes first, then unknown)
  const rand = mulberry32(((opts.seed ?? featuredDaySeed()) ^ 0x9e3779b9) >>> 0)
  const shuffled = cands.map(c => ({ ...c, r: rand() })).sort((a, b) => a.t - b.t || a.r - b.r)
  const out = row.slice()
  for (const { p } of shuffled) {
    if (out.length >= target) break
    if ((perShop.get(p.shop.id) || 0) >= maxPerShop) continue
    if (used.has(p.url) || usedTitles.has(normTitle(p.title))) continue
    const fam = productFamily(p.title)
    if (usedFamilies.has(fam)) continue
    used.add(p.url)
    usedTitles.add(normTitle(p.title))
    usedFamilies.add(fam)
    perShop.set(p.shop.id, (perShop.get(p.shop.id) || 0) + 1)
    out.push(p)
  }
  return out
}
