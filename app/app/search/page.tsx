import { Suspense } from 'react'
import { SiteShell } from '@/components/site-shell'
import { SearchExplorer } from '@/components/search-explorer'
import { CatalogTabs } from '@/components/catalog-tabs'
import { listCatalogProducts } from '@/lib/products'
import { COUNTRIES, DOCS } from '@/lib/listings'
import { getT } from '@/lib/i18n/get-locale'
import { pageShare } from '@/lib/og-meta'
import { hasQueryState, NOINDEX_FOLLOW } from '@/lib/seo'
import { serverShipChoice } from '@/lib/visitor-ship-server'

export function generateMetadata({ searchParams }: { searchParams?: Record<string, string | string[] | undefined> }) {
  const { t, locale } = getT()
  const q = (typeof searchParams?.q === 'string' ? searchParams.q : '').trim()
  const title = q ? `${t('products')} · ${q}` : t('products')
  const description = t('metaProductsDesc')
  const meta = pageShare(
    title,
    description,
    '/search',
    q ? { type: 'search', q } : { type: 'generic', title: t('products') },
    locale,
  )
  // Search, filter, sort and page states are never indexed; the canonical is the base path.
  return hasQueryState(searchParams) ? { ...meta, robots: NOINDEX_FOLLOW } : meta
}
import { categoryLabel, countryLabel } from '@/lib/i18n/shop-text'
import productCategories from '@/data/product-categories.json'

export const revalidate = 3600

export default async function SearchPage() {
  const { t, locale } = getT()
  // product-level categories that hold products (tools/product_category.py); shop categories only when that file is missing
  const prodCats = Object.keys(((productCategories as { cats?: Record<string, number> }).cats) || {})
  const cats = (prodCats.length ? prodCats : [...new Set(DOCS.map(d => d.category).filter((c): c is string => !!c))]).sort()
    .map(c => ({ value: c, label: categoryLabel(locale, c) }))
    .sort((a, b) => a.label.localeCompare(b.label, locale === 'pcm' ? 'en' : locale))
  const countries = COUNTRIES.map(c => ({ ...c, name: c.code === 'WW' ? t('shipsWorldwide') : countryLabel(locale, c.code, c.name) }))
    .sort((a, b) => a.name.localeCompare(b.name, locale === 'pcm' ? 'en' : locale))
  // Visitor "Ships to" default (cookie bls_ship > IP country); '' = any country.
  const defaultShips = serverShipChoice(undefined).cc
  const initial = await listCatalogProducts({ limit: 40, sort: 'relevance', ...(defaultShips ? { ships: defaultShips } : {}) })
  return (
    <SiteShell>
      <div className="mx-auto w-full max-w-6xl px-4 pt-8 sm:pt-10">
        <CatalogTabs active="products" />
      </div>
      <Suspense fallback={<div className="mx-auto max-w-6xl px-4 py-16 text-muted-foreground">{t('loadingEllipsis')}</div>}>
        <SearchExplorer countries={countries} categories={cats} initial={initial} defaultShips={defaultShips} />
      </Suspense>
    </SiteShell>
  )
}
