import { SiteShell } from '@/components/site-shell'
import { HomeV3 } from '@/components/home-v3'

import { getT } from '@/lib/i18n/get-locale'
import type { Metadata } from 'next'
import { shareMeta, siteOrigin } from '@/lib/og-meta'
import { siteStats, kilo, fmtN, jsonLd } from '@/lib/seo'

export async function generateMetadata(): Promise<Metadata> {
  const { locale } = getT()
  if (locale !== 'en') return { alternates: { canonical: siteOrigin() + '/' } }
  const st = await siteStats()
  const title = st.products > 0 ? `Shops That Accept Bitcoin – Search ${kilo(st.products)} Products` : 'Shops That Accept Bitcoin – Product Search'
  const description = st.products > 0
    ? `Search ${fmtN(st.products)} products from ${fmtN(st.shops)} online shops that accept Bitcoin. ${fmtN(st.lightning)} take Lightning. Live prices in the shop's currency, with sats.`
    : `Search online shops that accept Bitcoin. ${fmtN(st.lightning)} of ${fmtN(st.shops)} take Lightning. Live prices in the shop's currency, with sats.`
  return {
    title: { absolute: title },
    description,
    ...shareMeta({ title, description, path: '/', image: { type: 'home' }, locale }),
  }
}

export const revalidate = 3600

export default async function HomePage() {
  const origin = siteOrigin()

  const ld = [
    { '@context': 'https://schema.org', '@type': 'Organization', '@id': origin + '/#org', name: 'Bitcoin Listings', url: origin + '/', logo: origin + '/icon.png' },
    {
      '@context': 'https://schema.org', '@type': 'WebSite', '@id': origin + '/#website', name: 'Bitcoin Listings', url: origin + '/', publisher: { '@id': origin + '/#org' },
      potentialAction: { '@type': 'SearchAction', target: { '@type': 'EntryPoint', urlTemplate: origin + '/search?q={search_term_string}' }, 'query-input': 'required name=search_term_string' },
    },
  ]
  return (
    <SiteShell>
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: jsonLd(ld) }} />
      <HomeV3 deptHref={k => '/browse/' + k} />
    </SiteShell>
  )
}
