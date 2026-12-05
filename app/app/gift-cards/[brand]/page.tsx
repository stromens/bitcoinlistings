import type { Metadata } from 'next'
import Link from 'next/link'
import { notFound } from 'next/navigation'
import { SiteShell } from '@/components/site-shell'
import { getDoc } from '@/lib/listings'
import { shopPath } from '@/lib/shop-slug'
import { applyAffiliate, outboundRel } from '@/lib/affiliates'
import { pageShare, siteOrigin } from '@/lib/og-meta'
import { GIFT_BRANDS, fmtN, jsonLd } from '@/lib/seo'
import { getT } from '@/lib/i18n/get-locale'

export function generateMetadata({ params }: { params: { brand: string } }): Metadata {
  const { t, locale } = getT()
  const b = GIFT_BRANDS[params.brand]
  if (!b) return { title: t('notFoundTitle') }
  const m = b.shops.filter(s => s.lightning).length
  const title = m ? t('giftBrandTitleLn', { brand: b.name }) : t('giftBrandTitle', { brand: b.name })
  const description = m
    ? t('metaGiftBrandDescLn', { brand: b.name, shops: b.shops.length, ln: m, countries: fmtN(b.countries) })
    : t('metaGiftBrandDesc', { brand: b.name, shops: b.shops.length, countries: fmtN(b.countries) })
  return { ...pageShare(title, description, '/gift-cards/' + b.slug, { type: 'generic', title }, locale), title: { absolute: title } }
}

export default function GiftBrandPage({ params }: { params: { brand: string } }) {
  const { t } = getT()
  const b = GIFT_BRANDS[params.brand]
  if (!b) notFound()
  const origin = siteOrigin()
  const m = b.shops.filter(s => s.lightning).length
  const ld = [
    { '@context': 'https://schema.org', '@type': 'BreadcrumbList', itemListElement: [
      { '@type': 'ListItem', position: 1, name: 'Home', item: origin + '/' },
      { '@type': 'ListItem', position: 2, name: 'Gift cards', item: origin + '/gift-cards' },
      { '@type': 'ListItem', position: 3, name: b.name, item: `${origin}/gift-cards/${b.slug}` } ] },
    { '@context': 'https://schema.org', '@type': 'ItemList', name: `${b.name} gift cards`,
      itemListElement: b.shops.map((s, i) => ({ '@type': 'ListItem', position: i + 1, name: s.name, url: getDoc(s.shopId) ? origin + shopPath(s.shopId) : undefined })) },
  ]
  return (
    <SiteShell>
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: jsonLd(ld) }} />
      <div className="mx-auto max-w-4xl px-4 py-10">
        <h1 className="text-3xl sm:text-4xl font-bold tracking-tight">{t('giftBrandTitle', { brand: b.name })}</h1>
        <p className="mt-2 text-muted-foreground">{t('shopsCount', { n: b.shops.length })} · {t('lnAcceptCount', { n: m })} · {t('countriesCount', { n: fmtN(b.countries) })}</p>
        <div className="mt-6 overflow-x-auto rounded-2xl border border-border bg-card">
          <table className="w-full text-sm">
            <tbody>
              {b.shops.map(s => (
                <tr key={s.shopId} className="border-b border-border last:border-0">
                  <td className="px-4 py-3 font-medium">
                    {getDoc(s.shopId) ? <Link href={shopPath(s.shopId)} className="hover:text-primary">{s.name}</Link> : s.name}
                  </td>
                  <td className="px-4 py-3 text-muted-foreground">{[s.lightning ? t('lightning') : '', s.onchain ? t('onchain') : ''].filter(Boolean).join(' · ')}</td>
                  <td className="px-4 py-3 text-muted-foreground">{fmtN(s.countries)}</td>
                  <td className="px-4 py-3 text-right">
                    {s.url && <a href={applyAffiliate(s.url, s.shopId, 'product')} target="_blank" rel={outboundRel(s.shopId, s.url, 'product')} className="text-primary hover:underline">{s.name}</a>}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        <p className="mt-8 flex gap-x-5 text-sm text-muted-foreground">
          <Link href="/gift-cards" className="hover:text-foreground">{t('giftCards')}</Link>
          <Link href="/gift-cards/shops" className="hover:text-foreground">{t('shops')}</Link>
          <Link href="/lightning" className="hover:text-foreground">{t('lightning')}</Link>
        </p>
      </div>
    </SiteShell>
  )
}
