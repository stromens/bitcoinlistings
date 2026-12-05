import { Suspense } from 'react'
import { headers } from 'next/headers'
import { SiteShell } from '@/components/site-shell'
import { GiftCardExplorer } from '@/components/gift-card-explorer'
import { getGiftMeta, listGiftCards } from '@/lib/giftcards'
import { getT } from '@/lib/i18n/get-locale'
import { pageShare } from '@/lib/og-meta'
import { fmtN, hasQueryState, NOINDEX_FOLLOW, GIFT_PROVIDERS } from '@/lib/seo'
import { BOT_UA_RE } from '@/lib/seo-bots'

export function generateMetadata({ searchParams }: { searchParams?: Record<string, string | string[] | undefined> }) {
  const { t, locale } = getT()
  let title = t('giftCards')
  let description = t('metaGiftCardsDesc')
  const m = getGiftMeta()
  const sh = GIFT_PROVIDERS.length
  if (locale === 'en' && m.uniqueBrands > 0 && sh > 0) {
    const ln = GIFT_PROVIDERS.some(p => p.lightning)
    title = `Buy Gift Cards with Bitcoin – ${fmtN(m.uniqueBrands)} Brands, ${sh} Shops`
    description = `Gift cards from ${sh} shops that accept Bitcoin${ln ? ', Lightning included' : ''}. ${fmtN(m.uniqueBrands)} brands in ${m.countries.length} countries, by country and category.`
  }
  const meta = pageShare(title, description, '/gift-cards', { type: 'gift-cards', title: t('giftCards') }, locale)
  const withTitle = title !== t('giftCards') ? { ...meta, title: { absolute: title } } : meta
  return hasQueryState(searchParams) ? { ...withTitle, robots: NOINDEX_FOLLOW } : withTitle
}

export const dynamic = 'force-dynamic'

export default function GiftCardsPage() {
  const { t, locale } = getT()
  // Crawlers get the country-neutral page; real visitors keep the IP-country prefill.
  const bot = BOT_UA_RE.test(headers().get('user-agent') || '')
  const detected = bot ? '' : (headers().get('x-vercel-ip-country') || '').toUpperCase()
  const meta = getGiftMeta()
  const initial = listGiftCards({
    country: detected || 'all',
    includeGlobal: !!detected,
    limit: 40,
    sort: 'popular',
  })
  return (
    <SiteShell>
      <Suspense fallback={<div className="mx-auto max-w-6xl px-4 py-16 text-muted-foreground">{t('loadingEllipsis')}</div>}>
        <GiftCardExplorer
          meta={meta}
          initial={initial}
          detectedCountry={detected}
          {...(locale === 'en' && meta.uniqueBrands > 0 ? { heading: 'Buy gift cards with Bitcoin', answer: `${fmtN(meta.uniqueBrands)} brands · ${GIFT_PROVIDERS.length} shops · Lightning at ${GIFT_PROVIDERS.filter(p => p.lightning).length}` } : {})}
        />
      </Suspense>
    </SiteShell>
  )
}
