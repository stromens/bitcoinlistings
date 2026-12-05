import { NextRequest, NextResponse } from 'next/server'
import { ensureIndex, makeFilter, publicBusiness, productLinks } from '@/lib/listings'
import { localizeBusiness } from '@/lib/i18n/shop-text'
import { requestLang, langHeaders } from '@/lib/i18n/request-lang'
import { listCatalogProducts } from '@/lib/products'
import { BUY_BRANDS, brandCatalogPage, sampleProducts } from '@/lib/seo-buy'
import { serverTiming } from '@/lib/search/timing'
import { fetchPriceRates } from '@/lib/price-rates'
import { apiProductMoney } from '@/lib/api-product'
import { adultAllowed, isAdultDoc, isAdultCategory } from '@/lib/adult'
import { parseFacetParams } from '@/lib/search/product-facets'
import { resolveUnits, UNITS_COOKIE } from '@/lib/browse-facets'
import { resolveShipChoice } from '@/lib/visitor-ship'

export const dynamic = 'force-dynamic'

// search hint: the page's UI language (hl=, sent by the product grid), else the request language
function searchLang(hl: string | null, lang: string): string {
  const h = (hl || '').trim().toLowerCase()
  return /^[a-z]{2,3}$/.test(h) ? h : lang
}

export async function GET(request: NextRequest) {
  const lang = requestLang(request)
  const sp = new URL(request.url).searchParams
  const q = (sp.get('q') || '').trim()
  const country = sp.get('country') || 'all'
  const lightning = sp.get('lightning') || 'all'
  const category = sp.get('category') || 'all'
  const payment = sp.get('payment') || ''
  // ships absent: visitor default (cookie bls_ship > x-vercel-ip-country). ships=all: any country.
  const ships = sp.has('ships')
    ? (sp.get('ships') || 'all')
    : (resolveShipChoice(undefined, request.cookies.get('bls_ship')?.value, request.headers.get('x-vercel-ip-country')).cc || 'all')
  const shipu = sp.get('shipu') === '0' ? '0' : ''
  const sort = sp.get('sort') || 'relevance'
  const min = sp.get('min') || ''
  const max = sp.get('max') || ''
  const inStockOnly = sp.get('stock') === 'in'
  const tStart = performance.now()
  const ratesP = fetchPriceRates() // in parallel with the search

  if (sp.get('mode') === 'products') {
    const page = Math.max(1, parseInt(sp.get('page') || '1') || 1)
    const limit = Math.min(100, Math.max(1, parseInt(sp.get('limit') || '40') || 40))
    const shopId = (sp.get('shop') || sp.get('shopId') || '').trim()
    const seedParam = sp.get('seed')
    const seed = seedParam != null && seedParam !== '' && Number.isFinite(Number(seedParam)) ? Math.floor(Number(seedParam)) : undefined
    const needRates = sort === 'price-asc' || sort === 'price-desc' || !!min || !!max
    const store = sp.get('store') === 'esim' ? 'esim' as const : 'products' as const
    const brand = (sp.get('brand') || '').trim()
    if (brand && BUY_BRANDS.includes(brand)) {
      const slice = brandCatalogPage(brand, page, limit)
      const rates = (await ratesP)?.rates || null
      const products = sampleProducts(slice.items).map(p => {
        const money = apiProductMoney(p.price, p.currency, p.stock, p.priceCheckedAt, rates)
        const shop = localizeBusiness(p.shop, lang)
        return {
          ...p,
          sats: money.sats,
          approxUsd: money.approxUsd,
          inStock: money.inStock,
          priceAsOf: money.priceAsOf,
          shop: {
            ...p.shop,
            country: shop.country,
            shipsTo: shop.shipsTo,
            ...(shop.categoryLabel ? { categoryLabel: shop.categoryLabel } : {}),
          },
        }
      })
      return NextResponse.json({
        q, lang, mode: 'products', brand, total: slice.total, page: slice.page, limit: slice.limit, hasMore: slice.hasMore,
        products, shops: [],
      }, { headers: langHeaders({ 'Cache-Control': 'public, max-age=60, s-maxage=300, stale-while-revalidate=600', 'Server-Timing': serverTiming({}, tStart, performance.now(), performance.now()) }) })
    }
    const r = await listCatalogProducts({
      q, country, payment: payment || lightning, category, ships, shipu, sort, min, max, inStockOnly, rates: needRates ? (await ratesP)?.rates || null : null, page, limit, shopId: shopId || undefined, seed, store,
      lang: searchLang(sp.get('hl'), lang),
      withFacets: sp.get('facets') === '1' && store !== 'esim',
      facets: parseFacetParams(sp),
      units: resolveUnits(request.cookies.get(UNITS_COOKIE)?.value, request.headers.get('x-vercel-ip-country') || ''),
    })
    const tSearch = performance.now()
    const rates = (await ratesP)?.rates || null
    const tRates = performance.now()
    // Keep existing card-shaped fields (price stays the shop's price string). Only add API fields.
    const products = r.products.map(p => {
      const money = apiProductMoney(p.price, p.currency, p.stock, p.priceCheckedAt, rates)
      const shop = localizeBusiness(p.shop, lang)
      return {
        ...p,
        sats: money.sats,
        approxUsd: money.approxUsd,
        inStock: money.inStock,
        priceAsOf: money.priceAsOf,
        shop: {
          ...p.shop,
          country: shop.country,
          shipsTo: shop.shipsTo,
          ...(shop.categoryLabel ? { categoryLabel: shop.categoryLabel } : {}),
        },
      }
    })
    return NextResponse.json({
      q, lang, mode: 'products', ...(store === 'esim' ? { store } : {}), total: r.total, page: r.page, limit: r.limit, hasMore: r.hasMore,
      ...(r.seed != null ? { seed: r.seed } : {}),
      ...(r.facets ? { facets: r.facets, facetActive: r.facetActive, units: resolveUnits(request.cookies.get(UNITS_COOKIE)?.value, request.headers.get('x-vercel-ip-country') || '') } : {}),
      products, shops: [],
    }, { headers: langHeaders({ 'Cache-Control': 'public, max-age=60, s-maxage=300, stale-while-revalidate=600', 'Server-Timing': serverTiming(r.timing, tStart, tSearch, tRates) }) })
  }

  const rates = (await ratesP)?.rates || null
  const baseFilter = isAdultCategory(category) ? ((f => (d: Parameters<typeof f>[0]) => f(d) && isAdultDoc(d))(makeFilter(country, lightning, 'all', payment))) : makeFilter(country, lightning, category, payment)
  const showAdult = adultAllowed(q, category)
  const filter = (d: Parameters<typeof baseFilter>[0]) => baseFilter(d) && (showAdult || !isAdultDoc(d))
  const idx = await ensureIndex()
  const limit = Math.min(200, parseInt(sp.get('limit') || '50') || 50)
  if (!q) return NextResponse.json({ q, lang, results: [] }, { headers: langHeaders() })
  const hits = idx.search(q, { filter, limit })
  return NextResponse.json({
    q,
    lang,
    expanded: idx.expand(q).map(c => ({ concept: c.label, terms: [...c.variants.entries()].slice(0, 12) })),
    total: hits.length,
    results: hits.map(h => ({
      ...localizeBusiness(publicBusiness(h.doc), lang),
      score: Math.round(h.score * 100) / 100,
      matched: h.matched,
      reasons: h.reasons,
      products: productLinks(h.doc, h.products, rates),
    })),
  }, { headers: langHeaders() })
}
