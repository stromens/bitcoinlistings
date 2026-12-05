import { headers } from 'next/headers'
import Link from 'next/link'
import { SiteShell } from '@/components/site-shell'
import { CatalogTabs } from '@/components/catalog-tabs'
import { EsimCountryGrid, type EsimTile } from '@/components/esim-country-grid'
import { loadEsimMeta } from '@/lib/search/product-store'
import { DOCS } from '@/lib/listings'
import { shopPath } from '@/lib/shop-slug'
import { ShopIcon } from '@/components/shop-icon'
import { getT } from '@/lib/i18n/get-locale'
import { pageShare, siteOrigin } from '@/lib/og-meta'
import { getVet, acceptsLightning } from '@/lib/vet'
import { fmtN, jsonLd, breadcrumbList } from '@/lib/seo'
import { esimStats, gridSections, placeFlag, placeLabel } from '@/lib/esim'
import type { MessageKey } from '@/lib/i18n/t'
import { BOT_UA_RE } from '@/lib/seo-bots'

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

function label(locale: string, t: (k: MessageKey, v?: { n?: string }) => string, p: { slug: string; code: string; kind: 'country' | 'region' | 'other'; name: string }) {
  if (p.kind === 'country') return placeLabel(locale, p as never)
  if (p.kind === 'other') return t('esimOther')
  const k = REGION_KEY[p.code] || REGION_KEY[p.slug]
  return k ? t(k) : p.name
}

function asTile(locale: string, t: (k: MessageKey, v?: { n?: string }) => string, p: Parameters<typeof placeFlag>[0]): EsimTile {
  return { slug: p.slug, kind: p.kind, name: label(locale, t, p), n: p.n, flag: placeFlag(p) }
}

export async function generateMetadata() {
  const { t, locale } = getT()
  const s = esimStats()
  let title = t('esims')
  let description = t('metaEsimsDesc')
  if (locale === 'en' && s.products > 0 && s.countryTiles > 0) {
    title = `eSIM with Bitcoin – ${fmtN(s.products)} Plans, ${s.countryTiles} Countries`
    description = `${fmtN(s.products)} travel and data eSIM plans from shops that accept Bitcoin, organised by country.`
  }
  const meta = pageShare(title, description, '/esims', { type: 'generic', title: t('esims') }, locale)
  return locale === 'en' && title !== t('esims') ? { ...meta, title: { absolute: title } } : meta
}

export const revalidate = 3600

export default async function EsimsPage() {
  const { t, locale } = getT()
  const bot = BOT_UA_RE.test(headers().get('user-agent') || '')
  const detected = bot ? '' : (headers().get('x-vercel-ip-country') || '').toUpperCase()
  const sections = gridSections(locale, detected)
  const toTiles = (list: typeof sections.regions) => list.map(p => asTile(locale, t, p))
  const s = esimStats()
  const meta = await loadEsimMeta()
  const withPlans = new Set((meta?.shops || []).filter(sh => sh.count > 0).map(sh => sh.id))
  const listed = new Set([...(meta?.esimShops || []), ...withPlans])
  const shops = DOCS.filter(d => listed.has(d.id) && d.siteStatus !== 'dead')
    .sort((a, b) => Number(withPlans.has(b.id)) - Number(withPlans.has(a.id)) || a.name.trim().localeCompare(b.name.trim()))
  const ln = shops.filter(d => acceptsLightning(getVet(d.id)?.status)).length
  const origin = siteOrigin()
  const places = [...sections.regions, ...sections.popular, ...sections.countries, ...sections.other]
  const seen = new Set<string>()
  const uniquePlaces = places.filter(p => seen.has(p.slug) ? false : seen.add(p.slug))
  const ld = [
    breadcrumbList(origin, [{ name: 'Home', path: '/' }, { name: 'eSIMs', path: '/esims' }]),
    {
      '@context': 'https://schema.org',
      '@type': 'ItemList',
      name: 'eSIM plans by country',
      numberOfItems: uniquePlaces.length,
      itemListElement: uniquePlaces.map((p, i) => ({
        '@type': 'ListItem',
        position: i + 1,
        name: label(locale, t, p),
        url: `${origin}/esim/${p.slug}`,
      })),
    },
  ]
  if (shops.length > 0) {
    ld.push({
      '@context': 'https://schema.org',
      '@type': 'ItemList',
      name: 'eSIM shops that accept Bitcoin',
      numberOfItems: shops.length,
      itemListElement: shops.map((d, i) => ({
        '@type': 'ListItem',
        position: i + 1,
        name: d.name.trim(),
        url: origin + shopPath(d.id),
      })),
    })
  }
  return (
    <SiteShell>
      <script type="application/ld+json" dangerouslySetInnerHTML={{ __html: jsonLd(ld) }} />
      <div className="mx-auto w-full min-w-0 max-w-6xl overflow-x-hidden px-4 py-8 sm:py-10">
        <CatalogTabs active="esims" />
        <h1 className="mt-5 text-3xl font-bold tracking-tight sm:text-4xl">
          {locale === 'en' && s.products > 0 ? 'eSIM plans you can buy with Bitcoin' : t('browseEsims')}
        </h1>
        {s.products > 0 && (
          <p className="mt-2 max-w-2xl text-muted-foreground">
            {locale === 'en'
              ? `${fmtN(s.products)} plans · ${s.countryTiles} countries · ${ln} accept Lightning`
              : t('esimsToBrowse', { n: fmtN(s.products) })}
          </p>
        )}
        <EsimCountryGrid
          regions={toTiles(sections.regions)}
          popular={toTiles(sections.popular)}
          countries={toTiles(sections.countries)}
          other={toTiles(sections.other)}
        />
      </div>
      {shops.length > 0 && (
        <section className="mx-auto w-full max-w-6xl px-4 pb-12 pt-12">
          <h2 className="text-lg font-semibold tracking-tight">{t('esimShops')}</h2>
          <ul className="mt-3 flex flex-wrap gap-2">
            {shops.map(d => (
              <li key={d.id}>
                <Link href={shopPath(d.id)} className="inline-flex items-center gap-2 rounded-full border border-border bg-card px-3 py-1.5 text-sm hover:border-primary/40">
                  <ShopIcon fav={d.fav} lightning={!!d.lightningAccepted} size={16} />
                  <span>{d.name.trim()}</span>
                </Link>
              </li>
            ))}
          </ul>
        </section>
      )}
    </SiteShell>
  )
}
