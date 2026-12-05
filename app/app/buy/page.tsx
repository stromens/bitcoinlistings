import type { Metadata } from 'next'
import Link from 'next/link'
import { SiteShell } from '@/components/site-shell'
import { pageShare, siteOrigin } from '@/lib/og-meta'
import { siteStats, fmtN, jsonLd } from '@/lib/seo'
import { buyPages, buyBrandPages, buyCategoryPages } from '@/lib/seo-buy'
import { getT } from '@/lib/i18n/get-locale'

export async function generateMetadata(): Promise<Metadata> {
  const { t, locale } = getT()
  const st = await siteStats()
  const n = buyCategoryPages(true).length
  const b = buyBrandPages(true).length
  const title = b
    ? t('metaBuyTitleBrands', { n, b })
    : t('metaBuyTitle', { n })
  const description = b
    ? t('metaBuyDescBrands', { n, b, shops: fmtN(st.shops) })
    : t('metaBuyDesc', { n, shops: fmtN(st.shops) })
  return { ...pageShare(title, description, '/buy', { type: 'generic', title: t('buyWhatCan') }, locale), title: { absolute: title }, ...(n ? {} : { robots: { index: false, follow: true } }) }
}

export default function BuyHub() {
  const { t } = getT()
  const pages = buyPages(true)
  const categories = buyCategoryPages(true)
  const brands = buyBrandPages(true)
  const origin = siteOrigin()
  const ld = [
    { '@context': 'https://schema.org', '@type': 'BreadcrumbList', itemListElement: [
      { '@type': 'ListItem', position: 1, name: 'Home', item: origin + '/' },
      { '@type': 'ListItem', position: 2, name: 'Buy with Bitcoin', item: origin + '/buy' } ] },
    { '@context': 'https://schema.org', '@type': 'ItemList', name: 'What you can buy with Bitcoin',
      itemListElement: pages.map((p, i) => ({ '@type': 'ListItem', position: i + 1, name: p.title, url: `${origin}/buy/${p.slug}` })) },
  ]
  return (
    <SiteShell>
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: jsonLd(ld) }} />
      <div className="mx-auto max-w-6xl px-4 py-10">
        <h1 className="text-3xl sm:text-4xl font-bold tracking-tight">{t('buyWhatCan')}</h1>
        <ul className="mt-6 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
          {categories.map(p => (
            <li key={p.slug}>
              <Link href={`/buy/${p.slug}`} className="block rounded-2xl border border-border bg-card p-4 hover:border-primary/40 transition">
                <span className="font-semibold tracking-tight">{p.title}</span>
                <span className="mt-1 block text-xs text-muted-foreground">{t('shopsCount', { n: fmtN(p.shopCount) })}{p.kind === 'node' ? ` · ${t('uiProductsCount', { n: fmtN(p.products) })}` : ''}</span>
              </Link>
            </li>
          ))}
        </ul>
        {brands.length > 0 && (
          <ul className="mt-8 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-3">
            {brands.map(p => (
              <li key={p.slug}>
                <Link href={`/buy/${p.slug}`} className="block rounded-2xl border border-border bg-card p-4 hover:border-primary/40 transition">
                  <span className="font-semibold tracking-tight">{t('buyBrandWith', { brand: p.title })}</span>
                  <span className="mt-1 block text-xs text-muted-foreground">{t('uiProductsCount', { n: fmtN(p.products) })} · {t('shopsCount', { n: fmtN(p.shopCount) })}</span>
                </Link>
              </li>
            ))}
          </ul>
        )}
        <p className="mt-8 flex flex-wrap gap-x-5 gap-y-1 text-sm text-muted-foreground">
          <Link href="/gift-cards" className="hover:text-foreground">{t('giftCards')}</Link>
          <Link href="/esims" className="hover:text-foreground">{t('esims')}</Link>
          <Link href="/flights" className="hover:text-foreground">{t('navFlights')}</Link>
          <Link href="/hotels" className="hover:text-foreground">{t('navHotels')}</Link>
          <Link href="/lightning" className="hover:text-foreground">{t('lightning')}</Link>
        </p>
      </div>
    </SiteShell>
  )
}
