import Link from 'next/link'
import { SiteShell } from '@/components/site-shell'
import { collectionCounts, collectionKeys } from '@/lib/collections'
import { getT } from '@/lib/i18n/get-locale'
import { pageShare } from '@/lib/og-meta'

export function generateMetadata() {
  const { t, locale } = getT()
  return pageShare(t('guides'), t('metaGuidesDesc'), '/guides', { type: 'generic', title: t('guides') }, locale)
}

export default function GuidesPage() {
  const { t } = getT()
  const collections = collectionCounts().filter(c => c.count > 0 && !['coffee', 'clothing', 'food-bitcoin', 'hosting', 'gift-cards'].includes(c.slug))
  return (
    <SiteShell>
      <div className="mx-auto max-w-6xl px-4 py-10">
        <h1 className="text-3xl sm:text-4xl font-bold tracking-tight">{t('guides')}</h1>
        <p className="mt-3 text-muted-foreground max-w-2xl">
          {t('guidesIntro')}
        </p>
        <ul className="mt-8 grid grid-cols-1 sm:grid-cols-2 gap-3">
          {collections.map(c => (
            <li key={c.slug}>
              <Link href={`/guide/${c.slug}`} className="block rounded-2xl border border-border bg-card p-5 hover:border-primary/40">
                <p className="font-semibold tracking-tight">{t(collectionKeys(c.slug).title)}</p>
                <p className="mt-1 text-sm text-muted-foreground">{t(collectionKeys(c.slug).teaser)}</p>
                <p className="mt-3 text-xs text-muted-foreground">{t('shopsCount', { n: c.count })}</p>
              </Link>
            </li>
          ))}
        </ul>
        <p className="mt-10 flex flex-wrap gap-x-5 gap-y-1.5 text-sm text-muted-foreground">
          <Link href="/buy" className="hover:text-foreground">{t('navBuy')}</Link>
          <Link href="/flights" className="hover:text-foreground">{t('navFlights')}</Link>
          <Link href="/hotels" className="hover:text-foreground">{t('navHotels')}</Link>
          <Link href="/esims" className="hover:text-foreground">{t('esims')}</Link>
          <Link href="/gift-cards" className="hover:text-foreground">{t('giftCards')}</Link>
          <Link href="/lightning" className="hover:text-foreground">{t('lightning')}</Link>
          <Link href="/recently-added" className="hover:text-foreground">{t('recentlyAdded')}</Link>
        </p>
      </div>
    </SiteShell>
  )
}
