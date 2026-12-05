import { NextRequest, NextResponse } from 'next/server'
import { loadShopFacets, applyShopFilters } from '@/lib/shop-facets'
import { parseFacetParams } from '@/lib/search/product-facets'
import { resolveUnits, UNITS_COOKIE } from '@/lib/browse-facets'
import { productsByIds, withStore } from '@/lib/search/product-store'
import { shipState } from '@/lib/shipto'
import { resolveShipChoice } from '@/lib/visitor-ship'

export const dynamic = 'force-dynamic'

function num(v: string | null): number | null {
  if (!v) return null
  const n = parseFloat(v.replace(',', '.'))
  return Number.isFinite(n) && n >= 0 ? n : null
}

/** Shop-page filters: products of one shop filtered by its precomputed facets (ps/sf), price, stock, sort. */
export async function GET(request: NextRequest) {
  const sp = new URL(request.url).searchParams
  const shopId = (sp.get('shop') || '').trim()
  if (!shopId) return NextResponse.json({ error: 'shop required' }, { status: 400 })
  const sf = await loadShopFacets(shopId)
  // Visitor "Ships to" default (ships absent: cookie bls_ship > IP). A shop page stays reachable; only its product grid
  // is hidden when the shop is known not to ship to the visitor country, and the visitor can switch to any country.
  const shipChoice = sp.has('ships')
    ? resolveShipChoice(sp.get('ships') || 'all', undefined, undefined)
    : resolveShipChoice(undefined, request.cookies.get('bls_ship')?.value, request.headers.get('x-vercel-ip-country'))
  const shipBlocked = !!shipChoice.cc && shipState(shopId, shipChoice.cc) === 'no'
  const cache = { headers: { 'Cache-Control': shipCacheControl(sp) } }
  if (!sf) return NextResponse.json({ available: false, shop: shopId, products: [], total: 0, facets: [],
    ships: shipChoice.cc || 'all', shipBlocked }, cache)
  const page = Math.max(1, parseInt(sp.get('page') || '1') || 1)
  const limit = Math.min(100, Math.max(1, parseInt(sp.get('limit') || '40') || 40))
  const units = resolveUnits(request.cookies.get(UNITS_COOKIE)?.value, request.headers.get('x-vercel-ip-country') || '')
  const r = applyShopFilters(sf, {
    selected: parseFacetParams(sp),
    units,
    includeOos: sp.get('oos') === '1',
    min: num(sp.get('min')),
    max: num(sp.get('max')),
    sort: sp.get('sort') || '',
  })
  const kept = shipBlocked ? [] : r.items
  const start = (page - 1) * limit
  const pageIdx = kept.slice(start, start + limit)
  const mainIds = pageIdx.filter(i => !sf.st || sf.st[i] === 0).map(i => sf.g[i])
  const esIds = pageIdx.filter(i => sf.st && sf.st[i] === 1).map(i => sf.g[i])
  const main = mainIds.length ? await productsByIds(mainIds) : []
  const es = esIds.length ? await withStore('es', () => productsByIds(esIds)) : []
  // productsByIds keeps id order within a store; re-merge in filtered order
  const products: unknown[] = []
  let mi = 0, ei = 0
  for (const i of pageIdx) {
    if (sf.st && sf.st[i] === 1) { if (ei < es.length) products.push(es[ei++]) }
    else if (mi < main.length) products.push(main[mi++])
  }
  return NextResponse.json({
    available: true, shop: shopId, total: kept.length, page, limit, hasMore: start + limit < kept.length,
    ships: shipChoice.cc || 'all', shipBlocked,
    currency: sf.cur || '', units,
    facets: r.facets, facetActive: r.active,
    products,
  }, cache)
}

/** The response depends on the visitor country when `ships` is not in the URL (cookie bls_ship / IP), so it must not be
 *  shared by the CDN across visitors. With an explicit `ships` the URL fully determines the result: cache as before. */
function shipCacheControl(sp: URLSearchParams): string {
  return sp.has('ships')
    ? 'public, max-age=60, s-maxage=300, stale-while-revalidate=600'
    : 'private, no-store'
}
