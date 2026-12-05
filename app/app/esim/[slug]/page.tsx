import Link from 'next/link'
import { getDoc, productUrl } from '@/lib/listings'
import { notFound } from 'next/navigation'
import { SiteShell } from '@/components/site-shell'
import { CatalogTabs } from '@/components/catalog-tabs'
import { EsimPlanList } from '@/components/esim-plan-list'
import { getT } from '@/lib/i18n/get-locale'
import { pageShare, siteOrigin } from '@/lib/og-meta'
import { fmtN, jsonLd, productJsonLd } from '@/lib/seo'
import { esimPlace, esimPlaces, esimPlansFor, placeFlag, placeLabel } from '@/lib/esim'
import { RegionArt, squareFlagUrl } from '@/components/esim-region-art'
import type { MessageKey } from '@/lib/i18n/t'

const REGION_KEY: Record<string, MessageKey> = {
  europe: 'esimEurope',
  eu: 'esimEu',
  asia: 'esimAsia',
  'southeast-asia': 'esimSoutheastAsia',
  'central-asia': 'esimCentralAsia',
  'east-asia': 'esimEastAsia',
  africa: 'esimAfrica',
  'north-africa': 'esimNorthAfrica',
  'middle-east': 'esimMiddleEast',
  mena: 'esimMena',
  gcc: 'esimGcc',
  caribbean: 'esimCaribbean',
  'north-america': 'esimNorthAmerica',
  'central-america': 'esimCentralAmerica',
  'south-america': 'esimSouthAmerica',
  'latin-america': 'esimLatinAmerica',
  oceania: 'esimOceania',
  balkans: 'esimBalkans',
  scandinavia: 'esimScandinavia',
  cis: 'esimCis',
  global: 'esimGlobal',
}

function labelOf(locale: string, t: (k: MessageKey) => string, p: NonNullable<ReturnType<typeof esimPlace>>) {
  if (p.kind === 'country') return placeLabel(locale, p)
  if (p.kind === 'other') return t('esimOther')
  const k = REGION_KEY[p.code] || REGION_KEY[p.slug]
  return k ? t(k) : p.name
}

export function generateStaticParams() {
  return esimPlaces().map(p => ({ slug: p.slug }))
}

export function generateMetadata({ params }: { params: { slug: string } }) {
  const { t, locale } = getT()
  const p = esimPlace(params.slug)
  if (!p) return { title: 'Not found' }
  const name = labelOf(locale, t, p)
  const title = locale === 'en' ? `eSIM for ${name} with Bitcoin` : `${t('esims')} · ${name}`
  const description = t('metaEsimCountryDesc', { country: name, n: fmtN(p.n) })
  const meta = pageShare(title, description, '/esim/' + p.slug, { type: 'generic', title }, locale)
  return locale === 'en' ? { ...meta, title: { absolute: title } } : meta
}

export const revalidate = 3600

export default function EsimCountryPage({ params }: { params: { slug: string } }) {
  const { t, locale } = getT()
  const p = esimPlace(params.slug)
  if (!p) notFound()
  const name = labelOf(locale, t, p)
  const plans = esimPlansFor(p.slug)
  const origin = siteOrigin()
  const priced = plans.filter(x => x.price && x.currency)
  const listed = (priced.length >= 3 ? priced : plans).slice(0, 60)
  const ld: Record<string, unknown>[] = [
    {
      '@context': 'https://schema.org',
      '@type': 'BreadcrumbList',
      itemListElement: [
        { '@type': 'ListItem', position: 1, name: 'Home', item: origin + '/' },
        { '@type': 'ListItem', position: 2, name: t('esims'), item: origin + '/esims' },
        { '@type': 'ListItem', position: 3, name, item: `${origin}/esim/${p.slug}` },
      ],
    },
  ]
  if (listed.length > 0) {
    ld.push({
      '@context': 'https://schema.org',
      '@type': 'ItemList',
      name: `eSIM plans for ${name}`,
      numberOfItems: listed.length,
      itemListElement: listed.map((plan, i) => ({
        '@type': 'ListItem',
        position: i + 1,
        item: productJsonLd({
          name: plan.title,
          url: (getDoc(plan.shop.id) && plan.path ? productUrl(getDoc(plan.shop.id)!, plan.path) : plan.url) || undefined,
          image: plan.img,
          brand: plan.shop.name,
          price: plan.price,
          currency: plan.currency,
          stock: plan.stock,
          sellerName: plan.shop.name,
        }),
      })),
    })
  }
  return (
    <SiteShell>
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: jsonLd(ld) }} />
      <div className="mx-auto w-full max-w-6xl px-4 pt-8 sm:pt-10">
        <CatalogTabs active="esims" />
        <div className="mt-8 mb-6 flex items-center gap-4">
          <span className="relative h-14 w-14 shrink-0 overflow-hidden rounded-md bg-muted shadow-sm ring-1 ring-border sm:h-16 sm:w-16">
            {p.kind === 'country' ? (
              // eslint-disable-next-line @next/next/no-img-element
              <img src={squareFlagUrl(placeFlag(p))} alt="" width={64} height={64} className="h-full w-full object-cover" />
            ) : (
              <RegionArt slug={p.slug} />
            )}
          </span>
          <div className="min-w-0">
            <p className="text-sm text-muted-foreground">
              <Link href="/esims" className="hover:text-foreground">{t('esims')}</Link>
            </p>
            <h1 className="text-3xl font-bold tracking-tight sm:text-4xl">{name}</h1>
            <p className="mt-1 text-muted-foreground">{t(p.n === 1 ? 'esimPlan' : 'esimPlans', { n: fmtN(p.n) })}</p>
          </div>
        </div>
        <EsimPlanList plans={plans} />
      </div>
    </SiteShell>
  )
}
