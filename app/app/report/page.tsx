import { SiteShell } from '@/components/site-shell'
import { ReportForm } from '@/components/report-form'
import { getDoc } from '@/lib/listings'
import { isProdRequest } from '@/lib/site-host-server'
import { getT } from '@/lib/i18n/get-locale'
import { pageShare } from '@/lib/og-meta'

export function generateMetadata() {
  const { t, locale } = getT()
  return pageShare(t('reportShop'), t('metaReportDesc'), '/report', { type: 'generic', title: t('reportShop') }, locale)
}

export default function ReportPage({ searchParams }: { searchParams: { shop?: string } }) {
  const { t } = getT()
  const doc = searchParams.shop ? getDoc(searchParams.shop) : undefined
  return (
    <SiteShell>
      <div className="mx-auto max-w-2xl px-4 py-10">
        <h1 className="text-3xl sm:text-4xl font-bold tracking-tight">{t('reportProblem')}</h1>
        <p className="mt-3 text-muted-foreground leading-relaxed">
          {t('reportIntro')}{' '}
          {isProdRequest() ? t('reportNotStoredProd') : t('reportNotStoredTest')}{' '}
          <a href="/submit" className="text-primary hover:underline">{t('submitShop')}</a>{t('reportSuggestTail')}
        </p>
        <div className="mt-8">
          <ReportForm shopId={doc?.id} shopName={doc?.name} shopUrl={doc?.website || undefined} />
        </div>
      </div>
    </SiteShell>
  )
}
