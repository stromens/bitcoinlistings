import { headers } from 'next/headers'
import type { Metadata } from 'next'
import { SiteShell } from '@/components/site-shell'
import { FlightsSearch } from '@/components/flights-search'
import { getT } from '@/lib/i18n/get-locale'
import { lookupAffiliate } from '@/lib/affiliates'
import { currencyForCountry, popularRoutes } from '@/lib/flights'
import { flightsT } from '@/lib/flights-i18n'
import { getVet, paymentMethods } from '@/lib/vet'

// Public page (rendered per request: currency and language follow the visitor).
export const dynamic = 'force-dynamic'

export async function generateMetadata(): Promise<Metadata> {
  const { locale } = getT()
  return { title: flightsT(locale)('flights') }
}

// shop id in data/affiliate_links.json (Travala)
const TRAVALA_ID = 'cme4rgpfd00clqr01w1gvdj9h'

function template(id: string, url: string): string {
  const hit = lookupAffiliate(id, url)
  return hit && hit.entry.mode === 'template' ? hit.entry.template : ''
}

export default async function FlightsPage() {
  const { locale } = getT()
  const cc = (headers().get('x-vercel-ip-country') || '').toUpperCase()
  return (
    <SiteShell>
      <FlightsSearch
        travalaTemplate={template(TRAVALA_ID, 'https://www.travala.com/')}
        // badges state only what our proof records (vet-status) say for each shop
        travalaPay={paymentMethods(getVet(TRAVALA_ID)?.status)}
        pricesEnabled={!!(process.env.TRAVELPAYOUTS_TOKEN || '').trim()}
        defaultCurrency={currencyForCountry(cc)}
        routes={popularRoutes(cc)}
        locale={locale}
      />
    </SiteShell>
  )
}
