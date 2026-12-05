import { SubmissionForm } from '@/components/submission-form'
import { Header } from '@/components/header'
import { SiteFooter } from '@/components/site-footer'
import Link from 'next/link'
import { isProdRequest } from '@/lib/site-host-server'
import { ArrowLeft } from 'lucide-react'
import { getT } from '@/lib/i18n/get-locale'
import { pageShare } from '@/lib/og-meta'
import { BUSINESS_CATEGORIES } from '@/lib/constants'
import { categoryLabel } from '@/lib/i18n/shop-text'

export function generateMetadata() {
  const { t, locale } = getT()
  return pageShare(t('submitShop'), t('submitIntro'), '/submit', { type: 'generic', title: t('submitShop') }, locale)
}

export default function SubmitPage() {
  const { t, locale } = getT()
  return (
    <div className="min-h-screen bg-background flex flex-col">
      <Header />
      <main className="flex-1 py-10 px-4">
        <div className="container mx-auto max-w-2xl">
          <Link
            href="/"
            className="inline-flex items-center text-sm text-muted-foreground hover:text-foreground mb-6"
          >
            <ArrowLeft className="h-4 w-4 mr-2" />
            {t('backToDirectory')}
          </Link>

          <h1 className="text-3xl md:text-4xl font-bold tracking-tight mb-3">
            {t('submitShop')}
          </h1>
          <p className="text-muted-foreground text-lg leading-relaxed">
            {t('submitIntro')}
          </p>

          {isProdRequest() ? <div className="mb-8" /> : (
            <div className="mt-6 mb-8 rounded-2xl border border-border bg-card px-4 py-3 text-sm text-muted-foreground">
              {t('submitTestNote')}
            </div>
          )}

          <SubmissionForm categoryLabels={Object.fromEntries(BUSINESS_CATEGORIES.map(c => [c, categoryLabel(locale, c)]))} />
        </div>
      </main>
      <SiteFooter />
    </div>
  )
}
