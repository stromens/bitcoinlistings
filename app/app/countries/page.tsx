import Link from 'next/link'
import { SiteShell } from '@/components/site-shell'
import { NearMe } from '@/components/near-me'
import { countryShopCounts } from '@/lib/collections'
import { getT } from '@/lib/i18n/get-locale'
import { pageShare } from '@/lib/og-meta'
import { PSEUDO_COUNTRIES } from '@/lib/seo'
import { countryLabel } from '@/lib/i18n/shop-text'

export function generateMetadata() {
  const { t, locale } = getT()
  return pageShare(t('shopsByCountry'), t('metaCountriesDesc'), '/countries', { type: 'generic', title: t('shopsByCountry') }, locale)
}

export default function CountriesPage() {
  const { t, locale } = getT()
  const countries = countryShopCounts().filter(c => !PSEUDO_COUNTRIES.has(c.code.toUpperCase()))
  return (
    <SiteShell>
      <div className="mx-auto max-w-6xl px-4 py-10">
        <h1 className="text-3xl sm:text-4xl font-bold tracking-tight">{t('shopsByCountry')}</h1>
        <p className="mt-3 text-muted-foreground max-w-2xl">
          {t('countriesIntro')}
        </p>
        <div className="mt-5"><NearMe codes={countries.map(c => c.code)} /></div>
        <ul className="mt-8 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2">
          {countries.map(c => (
            <li key={c.code}>
              <Link href={`/country/${c.code.toLowerCase()}`} className="flex items-center justify-between gap-3 rounded-2xl border border-border bg-card px-4 py-3 hover:border-primary/40">
                <span className="inline-flex items-center gap-2 min-w-0">
                  {/* eslint-disable-next-line @next/next/no-img-element */}
                  <img src={c.flagUrl} alt="" className="h-5 w-5 rounded-sm object-cover" />
                  <span className="font-medium truncate">{c.code === 'WW' ? t('shipsWorldwide') : countryLabel(locale, c.code, c.name)}</span>
                </span>
                <span className="text-sm text-muted-foreground">{c.count}</span>
              </Link>
            </li>
          ))}
        </ul>
      </div>
    </SiteShell>
  )
}
