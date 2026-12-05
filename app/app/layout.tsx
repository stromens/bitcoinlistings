import type { Metadata, Viewport } from 'next'
import { Plus_Jakarta_Sans } from 'next/font/google'
import './globals.css'
import { Providers } from './providers'
import { getT } from '@/lib/i18n/get-locale'
import { isProdRequest } from '@/lib/site-host-server'
import { ogImageUrl } from '@/lib/og-meta'
import seoConfig from '@/data/seo-config.json'

const sans = Plus_Jakarta_Sans({
  subsets: ['latin'],
  display: 'swap',
  variable: '--font-sans',
})

const TEST_SITE = (process.env.NEXT_PUBLIC_TEST_SITE_URL || 'http://localhost:3000')
const PROD_SITE = 'https://bitcoinlistings.org'

// Live host (bitcoinlistings.org): indexable, canonical on the real domain.
// Any other host (the test copy): noindex.
export function generateMetadata(): Metadata {
  const prod = isProdRequest()
  const SITE = prod ? PROD_SITE : TEST_SITE
  const { t, locale } = getT()
  const metaTitle = t('metaSiteTitle')
  const metaShort = t('metaSiteDescShort')
  return {
  metadataBase: new URL(SITE),
  title: {
    default: metaTitle,
    template: '%s · Bitcoin Listings',
  },
  description: t('metaSiteDesc'),
  applicationName: 'Bitcoin Listings',
  openGraph: {
    type: 'website',
    locale: locale === 'en' ? 'en_US' : locale,
    url: SITE,
    siteName: 'Bitcoin Listings',
    title: metaTitle,
    description: metaShort,
    images: [{ url: ogImageUrl({ type: 'home', lang: locale }, SITE), width: 1200, height: 630, type: 'image/png', alt: metaTitle }],
  },
  twitter: {
    card: 'summary_large_image',
    title: metaTitle,
    description: metaShort,
    images: [ogImageUrl({ type: 'home', lang: locale }, SITE)],
  },
  robots: prod ? { index: true, follow: true } : { index: false, follow: false },
  // Search Console / Bing tags: only emitted once a token is put in data/seo-config.json.
  ...(prod && (seoConfig.googleSiteVerification || seoConfig.bingSiteVerification)
    ? { verification: { ...(seoConfig.googleSiteVerification ? { google: seoConfig.googleSiteVerification } : {}), ...(seoConfig.bingSiteVerification ? { other: { 'msvalidate.01': seoConfig.bingSiteVerification } } : {}) } }
    : {}),
  }
}

export const viewport: Viewport = {
  themeColor: [
    { media: '(prefers-color-scheme: light)', color: '#F7F4EF' },
    { media: '(prefers-color-scheme: dark)', color: '#141210' },
  ],
  width: 'device-width',
  initialScale: 1,
}

export default function RootLayout({ children }: { children: React.ReactNode }) {
  const { locale, dir } = getT()
  return (
    <html lang={locale} dir={dir} suppressHydrationWarning>
      <body className={`${sans.className} ${sans.variable}`}>
        <Providers locale={locale}>{children}</Providers>
      </body>
    </html>
  )
}
