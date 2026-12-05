import { NextResponse } from 'next/server'
import { getDocByRef, publicBusiness } from '@/lib/listings'
import { localizeBusiness } from '@/lib/i18n/shop-text'
import { requestLang, langHeaders } from '@/lib/i18n/request-lang'
import { paymentLabel, paymentMethods } from '@/lib/vet'

export const dynamic = 'force-dynamic'

export async function GET(req: Request, { params }: { params: { id: string } }) {
  const doc = getDocByRef(params.id)
  if (!doc) return NextResponse.json({ error: 'Not found' }, { status: 404 })
  const lang = requestLang(req)
  const b = localizeBusiness(publicBusiness(doc), lang)
  const payment = paymentLabel(b.vetStatus)
  const payments = paymentMethods(b.vetStatus)
  return NextResponse.json({
    id: b.id,
    slug: b.slug,
    name: b.name.trim(),
    website: b.website || null,
    country: b.country,
    category: b.category || null,
    ...(b.categoryLabel ? { categoryLabel: b.categoryLabel } : {}),
    description: b.description || null,
    sells: b.sells || null,
    tags: b.tags || [],
    payment,
    payments,
    url: b.url,
    lang,
  }, { headers: langHeaders() })
}
