import Link from 'next/link'
import { LanguageSwitcher } from '@/components/language-switcher'
import { getT } from '@/lib/i18n/get-locale'
import { isProdRequest } from '@/lib/site-host-server'

export function SiteFooter() {
  const { t } = getT()
  return (
    <footer className="border-t border-border mt-8">
      <div className="mx-auto max-w-6xl px-4 py-10 flex flex-col gap-6 sm:flex-row sm:items-start sm:justify-between">
        <div className="max-w-md">
          <p className="font-semibold tracking-tight">{t('siteName')}</p>
          <p className="mt-2 text-sm text-muted-foreground leading-relaxed">
            {t('footerBlurb')}
          </p>
        </div>
        <nav className="grid grid-cols-2 gap-x-8 gap-y-2 text-sm">
          <Link href="/search" className="hover:text-primary">{t('products')}</Link>
          <Link href="/gift-cards" className="hover:text-primary">{t('giftCards')}</Link>
          <Link href="/esims" className="hover:text-primary">{t('esims')}</Link>
          <Link href="/shops" className="hover:text-primary">{t('allShopsNav')}</Link>
          <Link href="/lightning" className="hover:text-primary">{t('lightning')}</Link>
          <Link href="/buy" className="hover:text-primary">{t('navBuy')}</Link>
          <Link href="/guides" className="hover:text-primary">{t('guides')}</Link>
          <Link href="/countries" className="hover:text-primary">{t('countries')}</Link>
          <Link href="/recently-added" className="hover:text-primary">{t('recentlyAdded')}</Link>
          <Link href="/discover" className="hover:text-primary">{t('discover')}</Link>
          <Link href="/developers" className="hover:text-primary">{t('developers')}</Link>
          <Link href="/submit" className="hover:text-primary">{t('submitShop')}</Link>
          <Link href="/report" className="hover:text-primary">{t('reportShop')}</Link>
        </nav>
      </div>
      <div className="mx-auto max-w-6xl px-4 pb-8 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between text-xs text-muted-foreground">
        {isProdRequest() ? <p /> : <p>{t('testFooter')}</p>}
        <LanguageSwitcher />
      </div>
    </footer>
  )
}
