import { SiteShell } from '@/components/site-shell'
import { DiscoverButton } from '@/components/discover-button'
import { BusinessCard } from '@/components/business-card'
import { todaysFind } from '@/lib/collections'
import { getT } from '@/lib/i18n/get-locale'
import { pageShare } from '@/lib/og-meta'
import { localizeBusiness } from '@/lib/i18n/shop-text'

export function generateMetadata() {
  const { t, locale } = getT()
  return { ...pageShare(t('discover'), t('metaDiscoverDesc'), '/discover', { type: 'generic', title: t('discover') }, locale), robots: { index: false, follow: true } }
}

export default function DiscoverPage() {
  const { t, locale } = getT()
  const pickRaw = todaysFind()
  const pick = pickRaw ? localizeBusiness(pickRaw, locale) : null
  return (
    <SiteShell>
      <div className="mx-auto max-w-3xl px-4 py-12 text-center">
        <h1 className="text-3xl sm:text-4xl font-bold tracking-tight">{t('discoverTitle')}</h1>
        <p className="mt-3 text-muted-foreground">
          {t('discoverIntro')}
        </p>
        <div className="mt-6 flex justify-center">
          <DiscoverButton label={t('showAnotherShop')} />
        </div>
        {pick && (
          <div className="mt-12 text-left">
            <h2 className="text-lg font-semibold mb-4 text-center">{t('todaysFind')}</h2>
            <BusinessCard business={pick} />
          </div>
        )}
      </div>
    </SiteShell>
  )
}
