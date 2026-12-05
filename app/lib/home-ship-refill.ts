import { nodeItems, type BrowseTree } from '@/lib/browse'
import { productsByIds } from '@/lib/search/product-store'
import { shipState } from '@/lib/shipto'
import { shipTier } from '@/lib/visitor-ship'
import { HOME_EXCLUDE } from '@/lib/home-mockup'
import { productFamily, isCollageItem, homeRowFitsDept } from '@/lib/home-row-quality'
import type { PublicProduct } from '@/lib/products'

const EXCLUDE_SHOP = /prop money|guns?\b|ammo|peptide|research/i

/** Refill a homepage "Top picks" row that the visitor ships-to default cut below `min` items.
 *  Candidates: the department's own browse items (in stock, with a photo, not excluded), known-yes first, then
 *  unknown-ships shops; known-no never. Existing row items keep their place; new items are appended. */
export async function refillHomeRow(tree: BrowseTree | null, dept: string, row: PublicProduct[], shipCC: string, min = 3, target = 8): Promise<PublicProduct[]> {
  if (!tree || !shipCC || row.length >= min) return row
  const items = await nodeItems(tree, dept)
  const cand = items.filter(it => it.o < 3).slice(0, 240)
  const prods = await productsByIds(cand.map(it => it.g))
  const used = new Set(row.map(p => p.url || p.title))
  const usedFamilies = new Set(row.map(p => productFamily(p.title)))
  const perShop = new Map<string, number>()
  for (const p of row) perShop.set(p.shop.id, (perShop.get(p.shop.id) || 0) + 1)
  const pool: { p: PublicProduct; t: number }[] = []
  for (const p of prods) {
    if (!p || !p.img || p.stock === 'out') continue
    if (used.has(p.url || p.title)) continue
    if (HOME_EXCLUDE.test(p.title) || EXCLUDE_SHOP.test(p.shop.name) || isCollageItem(p) || !homeRowFitsDept(dept, p.title)) continue
    if (usedFamilies.has(productFamily(p.title))) continue
    const st = shipState(p.shop.id, shipCC)
    if (st === 'no') continue
    pool.push({ p, t: shipTier(shipCC, st, p.shop.country?.code) })
  }
  pool.sort((a, b) => a.t - b.t)
  const out = row.slice()
  for (const { p } of pool) {
    if (out.length >= target) break
    if ((perShop.get(p.shop.id) || 0) >= 2) continue
    const fam = productFamily(p.title)
    if (usedFamilies.has(fam)) continue
    used.add(p.url || p.title)
    usedFamilies.add(fam)
    perShop.set(p.shop.id, (perShop.get(p.shop.id) || 0) + 1)
    out.push(p)
  }
  return out
}
