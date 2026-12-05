import { NextRequest, NextResponse } from 'next/server'
import { DOCS, getIndex, makeFilter, publicBusiness as publicBusinessEn, productLinks } from '@/lib/listings'
import { isLocale } from '@/lib/i18n/locales'
import { localizeBusiness } from '@/lib/i18n/shop-text'
import { adultAllowed, isAdultDoc, isAdultCategory } from '@/lib/adult'

export const dynamic = 'force-dynamic'

// Same response shape as the live site's /api/businesses, but backed by the read-only snapshot
// and the new ranked product search (when ?search= is given).
export async function GET(request: NextRequest) {
  const sp = new URL(request.url).searchParams
  const langParam = sp.get('lang')
  const lang = isLocale(langParam) ? langParam : 'en'
  const publicBusiness = (d: Parameters<typeof publicBusinessEn>[0]) => localizeBusiness(publicBusinessEn(d), lang)
  const page = Math.max(1, parseInt(sp.get('page') || '1'))
  const limit = Math.min(5000, Math.max(1, parseInt(sp.get('limit') || '50')))
  const country = sp.get('country') || 'all'
  const lightning = sp.get('lightning') || 'all'
  const payment = sp.get('payment') || ''
  const category = sp.get('category') || 'all'
  const search = (sp.get('search') || '').trim()
  const sort = sp.get('sort') || 'name'
  // Adult category = every adult shop (business category Adult or flagged adult by the index build)
  const baseFilter = isAdultCategory(category) ? ((f => (d: Parameters<typeof f>[0]) => f(d) && isAdultDoc(d))(makeFilter(country, lightning, 'all', payment))) : makeFilter(country, lightning, category, payment)
  const showAdult = adultAllowed(search, category)
  const filter = (d: Parameters<typeof baseFilter>[0]) => baseFilter(d) && (showAdult || !isAdultDoc(d))

  let rows: any[]
  if (search) {
    const hits = getIndex().search(search, { filter })
    rows = hits.map(h => ({ ...publicBusiness(h.doc), match: { score: Math.round(h.score * 100) / 100, matched: h.matched, reasons: h.reasons, products: productLinks(h.doc, h.products) } }))
    if (sort === 'newest') rows.sort((a, b) => String(b.createdAt).localeCompare(String(a.createdAt)))
    else if (sort === 'name') rows.sort((a, b) => a.name.trim().localeCompare(b.name.trim()))
  } else {
    rows = DOCS.filter(filter).map(publicBusiness)
    if (sort === 'newest') rows.sort((a, b) => String(b.createdAt).localeCompare(String(a.createdAt)))
    else rows.sort((a, b) => a.name.trim().localeCompare(b.name.trim()))
  }
  const totalCount = rows.length
  const start = (page - 1) * limit
  return NextResponse.json({
    businesses: rows.slice(start, start + limit),
    pagination: { page, limit, totalCount, totalPages: Math.ceil(totalCount / limit), hasMore: start + limit < totalCount },
    searchMode: search ? 'ranked' : 'none',
  })
}

export async function POST() {
  return NextResponse.json({ error: 'Listings are changed through Submit a shop or admin.' }, { status: 403 })
}
