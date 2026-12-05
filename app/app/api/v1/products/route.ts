import { NextRequest, NextResponse } from 'next/server'
import { listCatalogProducts } from '@/lib/products'
import { serverTiming } from '@/lib/search/timing'
import { fetchPriceRates } from '@/lib/price-rates'
import { apiProductMoney, paymentMethod } from '@/lib/api-product'
import { getDoc } from '@/lib/listings'
import { localizeBusiness } from '@/lib/i18n/shop-text'
import { requestLang, langHeaders } from '@/lib/i18n/request-lang'
import { shopPath, shopSlug } from '@/lib/shop-slug'

export const dynamic = 'force-dynamic'

export async function GET(request: NextRequest) {
  const lang = requestLang(request)
  const sp = new URL(request.url).searchParams
  const q = (sp.get('q') || '').trim()
  const country = sp.get('country') || 'all'
  const category = sp.get('category') || 'all'
  const payment = sp.get('payment') || sp.get('lightning') || 'all'
  const ships = sp.get('ships') || 'all'
  const shipu = sp.get('shipu') === '0' ? '0' : ''
  const sort = sp.get('sort') || 'relevance'
  const min = sp.get('min') || ''
  const max = sp.get('max') || ''
  const inStockOnly = sp.get('stock') === 'in'
  const page = Math.max(1, parseInt(sp.get('page') || '1') || 1)
  const limit = Math.min(100, Math.max(1, parseInt(sp.get('limit') || '40') || 40))
  const tStart = performance.now()
  const ratesP = fetchPriceRates() // in parallel with the search

  const shopId = (sp.get('shop') || sp.get('shopId') || '').trim()
  const seedParam = sp.get('seed')
  const seed = seedParam != null && seedParam !== '' && Number.isFinite(Number(seedParam)) ? Math.floor(Number(seedParam)) : undefined
  const needRates = sort === 'price-asc' || sort === 'price-desc' || !!min || !!max
  const r = await listCatalogProducts({
    q, country, payment, category, ships, shipu, sort, min, max, inStockOnly, rates: needRates ? (await ratesP)?.rates || null : null, page, limit, shopId: shopId || undefined, seed,
  })
  const tSearch = performance.now()
  const rates = (await ratesP)?.rates || null
  const tRates = performance.now()

  const products = r.products.map(p => {
    const money = apiProductMoney(p.price, p.currency, p.stock, p.priceCheckedAt, rates)
    const doc = getDoc(p.shop.id)
    const loc = doc
      ? localizeBusiness({
          id: doc.id,
          sells: doc.sells,
          description: doc.description,
          shipsTo: doc.shipsTo || p.shop.shipsTo,
          category: doc.category || p.shop.category,
          country: p.shop.country,
        }, lang)
      : null
    return {
      title: p.title,
      url: p.url,
      img: p.img,
      ...money,
      shop: {
        id: p.shop.id,
        slug: shopSlug(p.shop.id),
        name: p.shop.name,
        payment: paymentMethod(p.shop.vetStatus),
        url: shopPath(p.shop.id),
        ...(lang !== 'en' && loc?.sells ? { sells: loc.sells } : {}),
        ...(lang !== 'en' && loc?.category ? { category: loc.category } : {}),
        ...(lang !== 'en' && loc?.categoryLabel ? { categoryLabel: loc.categoryLabel } : {}),
      },
    }
  })

  return NextResponse.json({
    generatedAt: new Date().toISOString(),
    lang,
    q,
    total: r.total,
    page: r.page,
    limit: r.limit,
    hasMore: r.hasMore,
    ...(r.seed != null ? { seed: r.seed } : {}),
    products,
  }, { headers: langHeaders({ 'Cache-Control': 'public, max-age=60, s-maxage=300, stale-while-revalidate=600', 'Server-Timing': serverTiming(r.timing, tStart, tSearch, tRates) }) })
}
