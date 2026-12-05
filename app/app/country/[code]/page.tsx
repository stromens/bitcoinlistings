import type { Metadata } from 'next'
import Link from 'next/link'
import { notFound } from 'next/navigation'
import { SiteShell } from '@/components/site-shell'
import { PaymentBadge } from '@/components/payment-badge'
import { ShopIcon } from '@/components/shop-icon'
import { countryByCode, countryShopCounts } from '@/lib/collections'
import { ArrowLeft } from 'lucide-react'
import { getT } from '@/lib/i18n/get-locale'
import { pageShare, siteOrigin } from '@/lib/og-meta'
import { localizeBusiness, countryLabel } from '@/lib/i18n/shop-text'
import { publicBusiness } from '@/lib/listings'
import { shopPath } from '@/lib/shop-slug'
import { getVet, acceptsLightning } from '@/lib/vet'
import { countryGroups, countryIndexable, fmtN, jsonLd, NOINDEX_FOLLOW, PSEUDO_COUNTRIES } from '@/lib/seo'

export function generateStaticParams() {
  return countryShopCounts().map(c => ({ code: c.code.toLowerCase() }))
}

function facts(code: string) {
  const g = countryGroups().get(code.toUpperCase())
  const based = g?.based || []
  const ships = g?.ships || []
  const ln = [...based, ...ships].filter(d => acceptsLightning(getVet(d.id)?.status)).length
  return { based, ships, ln, n: based.length + ships.length, worldwide: g?.worldwide || 0 }
}

export function generateMetadata({ params }: { params: { code: string } }): Metadata {
  const c = countryByCode(params.code)
  const { t, locale } = getT()
  if (!c) return pageShare(t('countries'), t('metaCountriesDesc'), '/countries', { type: 'generic', title: t('countries') }, locale)
  const name = countryLabel(locale, c.code, c.name)
  const path = `/country/${params.code.toLowerCase()}`
  const noindex = !countryIndexable(c.code)
  if (locale === 'en' && !PSEUDO_COUNTRIES.has(c.code.toUpperCase())) {
    const f = facts(c.code)
    const title = `Shops That Accept Bitcoin in ${c.name} – ${fmtN(f.n)} Stores`
    const description = `${fmtN(f.n)} online shops that accept Bitcoin in ${c.name}${f.ln ? `, ${fmtN(f.ln)} with Lightning` : ''}. Based in ${c.name} or shipping there.`
    return { ...pageShare(title, description, path, { type: 'generic', title }, locale), title: { absolute: title }, ...(noindex ? { robots: NOINDEX_FOLLOW } : {}) }
  }
  const title = t('shopsInCountry', { country: name })
  return { ...pageShare(title, t('metaCountryDesc', { country: name }), path, { type: 'generic', title }, locale), ...(noindex ? { robots: NOINDEX_FOLLOW } : {}) }
}

function ShopRows({ docs, locale }: { docs: ReturnType<typeof facts>['based']; locale: string }) {
  return (
    <ul className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-2">
      {docs.map(d => {
        const b = localizeBusiness(publicBusiness(d), locale)
        return (
          <li key={d.id}>
            <Link href={shopPath(d.id)} className="flex items-center gap-3 rounded-2xl border border-border bg-card p-3 hover:border-primary/40">
              <ShopIcon fav={b.fav} lightning={b.vetStatus === 'PASS_LN'} size={32} className="rounded-lg" />
              <span className="min-w-0 flex-1">
                <span className="flex items-center gap-2">
                  <span className="font-medium truncate">{b.name.trim()}</span>
                  <PaymentBadge status={b.vetStatus} />
                </span>
                {(b.sells || b.description) && <span className="block text-xs text-muted-foreground truncate">{b.sells || b.description}</span>}
              </span>
            </Link>
          </li>
        )
      })}
    </ul>
  )
}

export default function CountryPage({ params }: { params: { code: string } }) {
  const country = countryByCode(params.code)
  if (!country) notFound()
  const { t, locale } = getT()
  const worldwidePseudo = PSEUDO_COUNTRIES.has(country.code.toUpperCase())
  const f = facts(country.code)
  const name = country.code === 'WW' ? t('shipsWorldwide') : countryLabel(locale, country.code, country.name)
  const en = locale === 'en' && !worldwidePseudo
  // WW / EU keep their old plain list (based-in only); real countries show based-in first, then shops shipping there.
  const based = worldwidePseudo ? [] : f.based
  const origin = siteOrigin()
  const listed = [...f.based, ...f.ships].slice(0, 50)
  const ld = en
    ? [
        {
          '@context': 'https://schema.org', '@type': 'BreadcrumbList',
          itemListElement: [
            { '@type': 'ListItem', position: 1, name: 'Home', item: origin + '/' },
            { '@type': 'ListItem', position: 2, name: 'Countries', item: origin + '/countries' },
            { '@type': 'ListItem', position: 3, name: country.name, item: `${origin}/country/${params.code.toLowerCase()}` },
          ],
        },
        {
          '@context': 'https://schema.org', '@type': 'ItemList', name: `Shops that accept Bitcoin in ${country.name}`,
          itemListElement: listed.map((d, i) => ({ '@type': 'ListItem', position: i + 1, name: d.name.trim(), url: origin + shopPath(d.id) })),
        },
      ]
    : []
  return (
    <SiteShell>
      {ld.length > 0 && <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: jsonLd(ld) }} />}
      <div className="mx-auto max-w-6xl px-4 py-10">
        <Link href="/countries" className="inline-flex items-center gap-2 text-sm text-muted-foreground hover:text-foreground">
          <ArrowLeft className="h-4 w-4" /> {t('allCountries')}
        </Link>
        <h1 className="mt-4 text-3xl sm:text-4xl font-bold tracking-tight inline-flex items-center gap-3">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img src={country.flagUrl} alt="" className="h-8 w-8 rounded-sm object-cover" />
          {en ? `Shops that accept Bitcoin in ${country.name}` : name}
        </h1>
        {en ? (
          <p className="mt-2 text-muted-foreground">
            {[
              f.based.length ? `${fmtN(f.based.length)} shops based in ${country.name}.` : '',
              f.ships.length ? `${fmtN(f.ships.length)} more ship there.` : '',
              f.worldwide ? `${fmtN(f.worldwide)} ship worldwide.` : '',
            ].filter(Boolean).join(' ')}
          </p>
        ) : (
          <p className="mt-2 text-muted-foreground">{t('shopsListedHere', { n: worldwidePseudo ? 0 : f.based.length })}</p>
        )}
        <div className="mt-8">
          {worldwidePseudo ? (
            <WorldwideList code={country.code} locale={locale} />
          ) : (
            <>
              <ShopRows docs={based} locale={locale} />
              {f.ships.length > 0 && (
                <div className="mt-6">
                  <ShopRows docs={f.ships} locale={locale} />
                </div>
              )}
            </>
          )}
        </div>
        <p className="mt-10 text-sm"><Link href="/shops" className="text-muted-foreground hover:text-foreground">{t('allShopsNav')}</Link></p>
      </div>
    </SiteShell>
  )
}

import { LISTABLE } from '@/lib/seo'
function WorldwideList({ code, locale }: { code: string; locale: string }) {
  const docs = LISTABLE.filter(d => d.country?.code?.toUpperCase() === code.toUpperCase()).sort((a, b) => a.name.trim().localeCompare(b.name.trim()))
  return <ShopRows docs={docs} locale={locale} />
}
