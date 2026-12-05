import { Suspense } from 'react'
import { SiteShell } from '@/components/site-shell'
import { BusinessDirectory } from '@/components/business-directory'
import { COUNTRIES, DOCS, publicBusiness, directoryStats, categoryCounts } from '@/lib/listings'
import { getT } from '@/lib/i18n/get-locale'
import { pageShare } from '@/lib/og-meta'
import { BUSINESS_CATEGORIES } from '@/lib/constants'
import { localizeBusiness, categoryLabel, countryLabel } from '@/lib/i18n/shop-text'
import { isAdultDoc } from '@/lib/adult'
import Link from 'next/link'
import { shopPath } from '@/lib/shop-slug'
import { LISTABLE, siteStats, fmtN, hasQueryState, NOINDEX_FOLLOW, countryGroups, PSEUDO_COUNTRIES } from '@/lib/seo'

export async function generateMetadata({ searchParams }: { searchParams?: Record<string, string | string[] | undefined> }) {
  const { t, locale } = getT()
  let title = t('allShopsNav')
  let description = t('metaShopsDesc')
  if (locale === 'en') {
    const st = await siteStats()
    title = `All ${fmtN(st.shops)} Shops That Accept Bitcoin, A–Z`
    description = `${fmtN(st.shops)} online shops that accept Bitcoin, by category and country. Filter by Lightning or on-chain.`
  }
  const meta = pageShare(title, description, '/shops', { type: 'generic', title }, locale)
  const withTitle = locale === 'en' ? { ...meta, title: { absolute: title } } : meta
  return hasQueryState(searchParams) ? { ...withTitle, robots: NOINDEX_FOLLOW } : withTitle
}

export default async function ShopsPage() {
  const { t, locale } = getT()
  const st = await siteStats()
  const az = [...LISTABLE].sort((a, b) => a.name.trim().localeCompare(b.name.trim()))
  const nCountries = [...countryGroups().keys()].filter(c => !PSEUDO_COUNTRIES.has(c)).length
  void nCountries
  const stats = directoryStats()
  // Adult shops are left out of the default list; the Adult category chip and adult searches show them.
  const listed = DOCS.filter(d => !isAdultDoc(d))
  const initial = [...listed]
    .sort((a, b) => a.name.trim().localeCompare(b.name.trim()))
    .slice(0, 50)
    .map(d => localizeBusiness(publicBusiness(d), locale))
  return (
    <SiteShell>
      <Suspense fallback={<div className="min-h-[50vh]" />}>
        <BusinessDirectory
          stats={stats}
          categories={categoryCounts().map(c => ({ ...c, label: categoryLabel(locale, c.name) }))}
          countries={COUNTRIES.map(c => ({ ...c, name: c.code === 'WW' ? t('shipsWorldwide') : countryLabel(locale, c.code, c.name) }))}
          initialBusinesses={initial}
          initialTotal={listed.length}
          showHero={false}
          showSearch={true}
          categoryLabels={Object.fromEntries(BUSINESS_CATEGORIES.map(c => [c, categoryLabel(locale, c)]))}
          {...(locale === 'en' ? { heading: 'Shops that accept Bitcoin', answer: `${fmtN(st.shops)} shops · ${fmtN(st.lightning)} accept Lightning · ${fmtN(st.countries)} countries` } : {})}
        />
      </Suspense>
      {/* Plain A–Z links so every shop page has an HTML crawl path (no JS needed). */}
      <nav className="mx-auto w-full max-w-6xl px-4 pb-12" aria-label="A–Z">
        <details>
          <summary className="cursor-pointer text-sm text-muted-foreground">A–Z</summary>
          <ul className="mt-3 columns-2 sm:columns-3 lg:columns-4 gap-6 text-sm">
            {az.map(d => (
              <li key={d.id} className="break-inside-avoid py-0.5"><Link href={shopPath(d.id)} className="text-muted-foreground hover:text-foreground">{d.name.trim()}</Link></li>
            ))}
          </ul>
        </details>
      </nav>
    </SiteShell>
  )
}
