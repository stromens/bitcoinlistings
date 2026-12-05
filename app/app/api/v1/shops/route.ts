import { NextRequest, NextResponse } from 'next/server'
import { DOCS, publicBusiness, directoryStats } from '@/lib/listings'
import { localizeBusiness } from '@/lib/i18n/shop-text'
import { requestLang, langHeaders } from '@/lib/i18n/request-lang'
import { paymentLabel, paymentMethods } from '@/lib/vet'

export const dynamic = 'force-dynamic'

export async function GET(request: NextRequest) {
  const lang = requestLang(request)
  const stats = directoryStats()
  const shops = DOCS.map(d => {
    const b = localizeBusiness(publicBusiness(d), lang)
    const payment = paymentLabel(b.vetStatus)
    const payments = paymentMethods(b.vetStatus)
    return {
      id: b.id,
      slug: b.slug,
      name: b.name.trim(),
      website: b.website || null,
      country: b.country?.name || null,
      countryCode: b.country?.code || null,
      category: b.category || null,
      ...(b.categoryLabel ? { categoryLabel: b.categoryLabel } : {}),
      sells: b.sells || null,
      payment,
      payments,
      url: b.url,
    }
  }).sort((a, b) => a.name.localeCompare(b.name))

  return NextResponse.json({
    generatedAt: new Date().toISOString(),
    lang,
    count: shops.length,
    stats: { total: stats.total, lightning: stats.lightning, onchain: stats.onchain, untested: stats.unverified },
    shops,
  }, { headers: langHeaders({ 'Cache-Control': 'public, max-age=300, s-maxage=600' }) })
}
