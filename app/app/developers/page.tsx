import { SiteShell } from '@/components/site-shell'
import { getT } from '@/lib/i18n/get-locale'
import { pageShare } from '@/lib/og-meta'

export function generateMetadata() {
  const { t, locale } = getT()
  return pageShare(t('developers'), t('metaDevelopersDesc'), '/developers', { type: 'generic', title: t('developers') }, locale)
}

export default function DevelopersPage() {
  const { t } = getT()
  const code = (s: string) => <code className="text-sm">{s}</code>
  const intro = t('devIntro', { a: '\u0001', b: '\u0002', c: '\u0003' }).split(/([\u0001-\u0003])/)
  return (
    <SiteShell>
      <div className="mx-auto max-w-3xl px-4 py-10">
        <h1 className="text-3xl sm:text-4xl font-bold tracking-tight">{t('devTitle')}</h1>
        <p className="mt-3 text-muted-foreground leading-relaxed">
          {intro.map((part, i) => part === '\u0001' ? <span key={i}>{code('lightning')}</span> : part === '\u0002' ? <span key={i}>{code('onchain')}</span> : part === '\u0003' ? <span key={i}>{code('null')}</span> : part)}
        </p>
        <h2 className="mt-8 text-lg font-semibold">{t('devJsonApi')}</h2>
        <ul className="mt-3 space-y-2 text-sm">
          <li><a className="text-primary hover:underline" href="/api/v1/shops">GET /api/v1/shops</a> — {t('devShops')}</li>
          <li>
            <a className="text-primary hover:underline" href="/api/search?q=coffee">GET /api/search?q=</a> — {t('devSearch')}. {t('devSearchDetail')}
          </li>
          <li>
            <a className="text-primary hover:underline" href="/api/v1/products?q=coffee&limit=40">GET /api/v1/products?q=&limit=</a> — {t('devProducts')}. {t('devProductsParams')}
          </li>
          <li><a className="text-primary hover:underline" href="/api/price">GET /api/price</a> — {t('devPrice')}</li>
        </ul>
        <p className="mt-4 text-sm text-muted-foreground leading-relaxed">{t('devLang')} {code('?lang=sv')}</p>
        <h2 className="mt-8 text-lg font-semibold">{t('devProductFields')}</h2>
        <ul className="mt-3 space-y-2 text-sm">
          <li>{code('price')} — {t('devFieldPrice')}</li>
          <li>{code('currency')} — {t('devFieldCurrency')}</li>
          <li>{code('sats')} — {t('devFieldSats')}</li>
          <li>{code('approxUsd')} — {t('devFieldApproxUsd')}</li>
          <li>{code('inStock')} — {t('devFieldInStock')}</li>
          <li>{code('priceAsOf')} — {t('devFieldPriceAsOf')}</li>
        </ul>
        <h2 className="mt-8 text-lg font-semibold">{t('devRssHeading')}</h2>
        <p className="mt-2 text-sm"><a className="text-primary hover:underline" href="/feed.xml">/feed.xml</a> — {t('devRss')}</p>
        <p className="mt-8 text-xs text-muted-foreground">{t('devMayChange')}</p>
      </div>
    </SiteShell>
  )
}
