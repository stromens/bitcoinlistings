import { NextRequest, NextResponse } from 'next/server'
import { getIndex, makeFilter, productLinks } from '@/lib/listings'
import { getVet } from '@/lib/vet'
import { isLocale } from '@/lib/i18n/locales'
import { shopText, countryLabel } from '@/lib/i18n/shop-text'
import { adultAllowed, isAdultDoc } from '@/lib/adult'

export const dynamic = 'force-dynamic'

export async function GET(request: NextRequest) {
  const sp = new URL(request.url).searchParams
  const q = (sp.get('q') || '').trim()
  const langParam = sp.get('lang')
  const lang = isLocale(langParam) ? langParam : 'en'
  if (q.length < 2) return NextResponse.json({ q, terms: [], businesses: [] })
  const baseFilter = makeFilter(sp.get('country') || 'all', sp.get('lightning') || 'all', sp.get('category') || 'all', sp.get('payment') || '')
  const showAdult = adultAllowed(q, sp.get('category'))
  const filter = (d: Parameters<typeof baseFilter>[0]) => baseFilter(d) && (showAdult || !isAdultDoc(d))
  const { terms, businesses } = getIndex().suggest(q, filter)
  return NextResponse.json({
    q, terms,
    businesses: businesses.map(h => ({
      id: h.doc.id, name: h.doc.name.trim(), website: h.doc.website, lightningAccepted: h.doc.lightningAccepted,
      fav: h.doc.fav, country: h.doc.country ? (h.doc.country.code === 'WW' ? h.doc.country.name : countryLabel(lang, h.doc.country.code, h.doc.country.name)) : null, flagUrl: h.doc.country?.flagUrl || '', category: h.doc.category, matched: h.matched.slice(0, 3), sells: shopText(lang, h.doc.id, 'sells', h.doc.sells), products: productLinks(h.doc, h.products).slice(0, 2),
      vetStatus: getVet(h.doc.id)?.status || null,
    })),
  }, { headers: { 'Cache-Control': 'public, max-age=60, s-maxage=300' } })
}
