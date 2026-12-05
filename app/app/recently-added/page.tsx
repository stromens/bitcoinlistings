import Link from 'next/link'
import { SiteShell } from '@/components/site-shell'
import { BusinessCard } from '@/components/business-card'
import { recentlyAdded } from '@/lib/collections'
import { formatDateLabel } from '@/lib/money'
import { getT } from '@/lib/i18n/get-locale'
import { pageShare, siteOrigin } from '@/lib/og-meta'
import { jsonLd, breadcrumbList } from '@/lib/seo'
import { shopPath } from '@/lib/shop-slug'

export function generateMetadata() {
  const { t, locale } = getT()
  return pageShare(t('recentlyAdded'), t('metaRecentDesc'), '/recently-added', { type: 'generic', title: t('recentlyAdded') }, locale)
}
import { localizeBusiness } from '@/lib/i18n/shop-text'

export default function VerifiedPage() {
  const { t, locale } = getT()
  const rows = recentlyAdded(48).map(r => ({ ...r, doc: localizeBusiness(r.doc, locale) }))
  const origin = siteOrigin()
  const ld = [
    breadcrumbList(origin, [{ name: 'Home', path: '/' }, { name: t('recentlyAdded'), path: '/recently-added' }]),
    {
      '@context': 'https://schema.org',
      '@type': 'ItemList',
      name: t('recentlyAdded'),
      numberOfItems: rows.length,
      itemListElement: rows.map((r, i) => ({
        '@type': 'ListItem',
        position: i + 1,
        name: r.doc.name.trim(),
        url: origin + shopPath(r.doc.id),
      })),
    },
  ]
  return (
    <SiteShell>
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: jsonLd(ld) }} />
      <div className="mx-auto max-w-6xl px-4 py-10">
        <h1 className="text-3xl sm:text-4xl font-bold tracking-tight">{t('recentlyAdded')}</h1>
        <p className="mt-3 text-muted-foreground max-w-2xl">
          {t('recentlyAddedIntro', { rss: 'RSS' }).split('RSS')[0]}
          <Link href="/feed.xml" className="text-primary hover:underline">{t('rss')}</Link>
          {t('recentlyAddedIntro', { rss: 'RSS' }).split('RSS')[1] || ''}
        </p>
        <div className="mt-8 grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-4">
          {rows.map(({ doc, at }) => {
            const date = formatDateLabel(at, locale)
            return (
              <div key={doc.id}>
                <BusinessCard business={doc} />
                {date && (
                  <p className="mt-1 px-1 text-xs text-muted-foreground">{t('addedOn', { date })}</p>
                )}
              </div>
            )
          })}
        </div>
        <p className="mt-10 flex flex-wrap gap-x-5 gap-y-1.5 text-sm text-muted-foreground">
          <Link href="/shops" className="hover:text-foreground">{t('allShopsNav')}</Link>
          <Link href="/lightning" className="hover:text-foreground">{t('lightning')}</Link>
          <Link href="/buy" className="hover:text-foreground">{t('navBuy')}</Link>
        </p>
      </div>
    </SiteShell>
  )
}
