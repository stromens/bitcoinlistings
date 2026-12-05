import Link from 'next/link'
import { Header } from '@/components/header'
import { SiteFooter } from '@/components/site-footer'
import { getT } from '@/lib/i18n/get-locale'

import type { Metadata } from 'next'

// One robots tag on 404s (the layout's index tag must not appear next to Next's noindex).
export const metadata: Metadata = { robots: { index: false, follow: false } }

export default function NotFound() {
  const { t } = getT()
  return (
    <div className="min-h-screen bg-background flex flex-col">
      <Header />
      <main className="flex-1 px-4 py-24 text-center">
        <h1 className="text-3xl font-bold tracking-tight">{t('notFoundTitle')}</h1>
        <p className="mt-3 text-muted-foreground">{t('notFoundBody')}</p>
        <Link href="/" className="mt-6 inline-flex rounded-full bg-primary px-5 py-2.5 text-sm font-medium text-primary-foreground">
          {t('backToDirectory')}
        </Link>
      </main>
      <SiteFooter />
    </div>
  )
}
