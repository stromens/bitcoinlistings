import type { Metadata } from 'next'
import Link from 'next/link'
import { SiteShell } from '@/components/site-shell'
import { getDoc } from '@/lib/listings'
import { shopPath } from '@/lib/shop-slug'
import { pageShare, siteOrigin } from '@/lib/og-meta'
import { GIFT_PROVIDERS, fmtN, jsonLd } from '@/lib/seo'
import { getT } from '@/lib/i18n/get-locale'

export function generateMetadata(): Metadata {
  const { t, locale } = getT()
  const n = GIFT_PROVIDERS.length
  const title = t('metaGiftShopsTitle', { n })
  const description = t('metaGiftShopsDesc', { n })
  return { ...pageShare(title, description, '/gift-cards/shops', { type: 'generic', title: t('giftShopsTitle') }, locale), title: { absolute: title } }
}

export default function GiftShopsPage() {
  const { t } = getT()
  const origin = siteOrigin()
  const rows = [...GIFT_PROVIDERS].sort((a, b) => b.cards - a.cards)
  const ld = [
    { '@context': 'https://schema.org', '@type': 'BreadcrumbList', itemListElement: [
      { '@type': 'ListItem', position: 1, name: 'Home', item: origin + '/' },
      { '@type': 'ListItem', position: 2, name: 'Gift cards', item: origin + '/gift-cards' },
      { '@type': 'ListItem', position: 3, name: 'Shops', item: origin + '/gift-cards/shops' } ] },
    { '@context': 'https://schema.org', '@type': 'ItemList', name: 'Gift card shops that accept Bitcoin',
      itemListElement: rows.map((p, i) => ({ '@type': 'ListItem', position: i + 1, name: p.name, url: getDoc(p.shopId) ? origin + shopPath(p.shopId) : undefined })) },
  ]
  return (
    <SiteShell>
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: jsonLd(ld) }} />
      <div className="mx-auto max-w-4xl px-4 py-10">
        <h1 className="text-3xl sm:text-4xl font-bold tracking-tight">{t('giftShopsTitle')}</h1>
        <div className="mt-6 overflow-x-auto rounded-2xl border border-border bg-card">
          <table className="w-full text-sm">
            <thead>
              <tr className="border-b border-border text-left text-xs text-muted-foreground">
                <th className="px-4 py-2 font-normal">{t('shop')}</th><th className="px-4 py-2 font-normal">{t('colCards')}</th><th className="px-4 py-2 font-normal">{t('lightning')}</th><th className="px-4 py-2 font-normal">{t('onchain')}</th>
              </tr>
            </thead>
            <tbody>
              {rows.map(p => (
                <tr key={p.shopId} className="border-b border-border last:border-0">
                  <td className="px-4 py-3 font-medium">{getDoc(p.shopId) ? <Link href={shopPath(p.shopId)} className="hover:text-primary">{p.name}</Link> : p.name}</td>
                  <td className="px-4 py-3 text-muted-foreground">{fmtN(p.cards)}</td>
                  <td className="px-4 py-3 text-muted-foreground">{p.lightning ? t('uiYes') : '–'}</td>
                  <td className="px-4 py-3 text-muted-foreground">{p.onchain ? t('uiYes') : '–'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="mt-8 flex gap-x-5 text-sm text-muted-foreground">
          <Link href="/gift-cards" className="hover:text-foreground">{t('giftCards')}</Link>
          <Link href="/lightning" className="hover:text-foreground">{t('lightning')}</Link>
        </p>
      </div>
    </SiteShell>
  )
}
