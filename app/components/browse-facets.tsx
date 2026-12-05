import Link from 'next/link'
import { BrowseUnitsToggle } from '@/components/browse-units-toggle'
import { getT } from '@/lib/i18n/get-locale'
import { facetLabel, facetValueLabel, facetChipLabel } from '@/lib/i18n/browse-labels'

export type FacetView = {
  k: string; l: string
  values: { slug: string; label: string; n: number; on: boolean; href: string }[]
}
export type ActiveChip = { label: string; href: string; slug?: string; k?: string }

function Groups({ facets, idPrefix }: { facets: FacetView[]; idPrefix: string }) {
  const { locale } = getT()
  return (
    <div className="space-y-4">
      {facets.map(f => (
        <fieldset key={idPrefix + f.k} className="min-w-0">
          <legend className="mb-1.5 text-xs font-medium uppercase tracking-wide text-muted-foreground">{facetLabel(locale, f.k, f.l)}</legend>
          <div className="flex flex-wrap gap-1.5">
            {f.values.map(v => (
              <Link key={v.slug} href={v.href} scroll={false} prefetch={false} rel="nofollow"
                aria-pressed={v.on}
                className={`inline-flex h-8 items-center gap-1 rounded-full border px-3 text-sm transition ${v.on ? 'border-foreground bg-foreground text-background' : 'bg-background text-foreground hover:border-foreground/50'}`}>
                <span>{facetValueLabel(locale, v.label)}</span>
              </Link>
            ))}
          </div>
        </fieldset>
      ))}
    </div>
  )
}

function ActiveChips({ active }: { active: ActiveChip[] }) {
  const { locale } = getT()
  return (
    <>
      {active.map(a => (
        <Link key={a.label} href={a.href} scroll={false} className="inline-flex h-8 shrink-0 items-center gap-1 rounded-full border border-foreground bg-foreground px-3 text-sm text-background">
          {facetChipLabel(locale, a.k, a.label)}<span aria-hidden className="text-background/70">×</span>
        </Link>
      ))}
    </>
  )
}

/** Low-key facet panel: sidebar on large screens; on small screens one "Filters" disclosure
 *  with the facet groups, plus the active choices as removable chips. */
export function BrowseFacetPanel({ facets, active, clearHref, units }: { facets: FacetView[]; active: ActiveChip[]; clearHref: string; units?: 'metric' | 'imperial' }) {
  const { t } = getT()
  const shownSlugs = new Set(facets.flatMap(f => f.values.map(v => v.slug)))
  const otherSystem = active.filter(a => a.slug && !shownSlugs.has(a.slug))
  if (!facets.length) return null
  return (
    <div className="min-w-0">
      <div className="lg:hidden">
        <details className="rounded-md border px-3 py-2" data-facet-sheet>
          <summary className="flex cursor-pointer list-none items-center justify-between text-sm font-medium [&::-webkit-details-marker]:hidden">
            <span>{t('uiFilters')}{active.length ? <span className="ml-1 tabular-nums text-muted-foreground">({active.length})</span> : null}</span>
          </summary>
          {units && <div className="mt-2"><BrowseUnitsToggle units={units} /></div>}
          <div className="mt-3 max-h-[70vh] overflow-y-auto">
            {active.length > 0 && <div className="mb-2 text-right"><Link href={clearHref} scroll={false} className="text-sm text-muted-foreground underline">{t('clear')}</Link></div>}
            <Groups facets={facets} idPrefix="m-" />
          </div>
        </details>
        {active.length > 0 && (
          <div className="-mx-4 mt-2 flex items-center gap-2 overflow-x-auto px-4 pb-1"><ActiveChips active={active} /></div>
        )}
      </div>
      <div className="hidden lg:block">
        <div className="mb-2 flex items-center justify-between">
          <span className="text-sm font-semibold">{t('uiFilters')}</span>
          {active.length > 0 && <Link href={clearHref} scroll={false} className="text-xs text-muted-foreground underline">{t('clear')}</Link>}
        </div>
        {units && <div className="mb-3"><BrowseUnitsToggle units={units} /></div>}
        {otherSystem.length > 0 && <div className="mb-3 flex flex-wrap gap-1.5"><ActiveChips active={otherSystem} /></div>}
        <Groups facets={facets} idPrefix="d-" />
      </div>
    </div>
  )
}
