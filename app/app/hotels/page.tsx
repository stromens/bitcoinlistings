import { headers } from 'next/headers'
import type { Metadata } from 'next'
import { SiteShell } from '@/components/site-shell'
import { HotelsSearch } from '@/components/hotels-search'
import { getT } from '@/lib/i18n/get-locale'
import { lookupAffiliate } from '@/lib/affiliates'
import { hotelCurrencyForCountry } from '@/lib/hotels'
import { hotelsT } from '@/lib/hotels-i18n'
import { getVet, paymentMethods } from '@/lib/vet'

// Public page (rendered per request: currency and language follow the visitor).
export const dynamic = 'force-dynamic'

export async function generateMetadata(): Promise<Metadata> {
  const { locale } = getT()
  return { title: hotelsT(locale)('hotels') }
}

// shop id in data/affiliate_links.json (Travala)
const TRAVALA_ID = 'cme4rgpfd00clqr01w1gvdj9h'

function template(id: string, url: string): string {
  const hit = lookupAffiliate(id, url)
  return hit && hit.entry.mode === 'template' ? hit.entry.template : ''
}

export default async function HotelsPage() {
  const { locale } = getT()
  const cc = (headers().get('x-vercel-ip-country') || '').toUpperCase()
  return (
    <SiteShell>
      <HotelsSearch travalaTemplate={template(TRAVALA_ID, 'https://www.travala.com/')} travalaPay={paymentMethods(getVet(TRAVALA_ID)?.status)} defaultCurrency={hotelCurrencyForCountry(cc)} locale={locale} />
    </SiteShell>
  )
}
