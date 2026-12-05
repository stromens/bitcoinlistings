'use client'

import { useI18n } from '@/components/i18n-provider'
import { facetLabel, facetValueLabel, facetChipLabel } from '@/lib/i18n/browse-labels'

export type SearchFacetView = { k: string; l: string; unit?: string; values: { slug: string; label: string; n: number; on: boolean }[] }
export type SearchFacetActive = { k: string; slug: string; label: string }

const COOKIE = 'bls_units'
function UnitsToggle({ units, onChange }: { units: 'metric' | 'imperial'; onChange: (u: 'metric' | 'imperial') => void }) {
  const { t } = useI18n()
  const btn = (u: 'metric' | 'imperial', label: string) => (
    <button type="button" onClick={() => onChange(u)} aria-pressed={units === u}
      className={`h-6 px-2 text-xs ${units === u ? 'bg-foreground text-background' : 'bg-background text-muted-foreground hover:text-foreground'}`}>
      {label}
    </button>
  )
  return (
    <div className="inline-flex overflow-hidden rounded-full border" role="group" aria-label={t('uiUnits')} data-units-toggle>
      {btn('metric', 'm / kg / L')}
      {btn('imperial', 'ft / lb / fl oz')}
    </div>
  )
}

function Groups({ facets, onToggle }: { facets: SearchFacetView[]; onToggle: (k: string, slug: string, on: boolean) => void }) {
  const { locale } = useI18n()
  return (
    <div className="space-y-4">
      {facets.map(f => (
        <fieldset key={f.k} className="min-w-0">
          <legend className="mb-1.5 text-xs font-medium uppercase tracking-wide text-muted-foreground">{facetLabel(locale, f.k, f.l)}</legend>
          <div className="flex flex-wrap gap-1.5">
            {f.values.map(v => (
              <button key={v.slug} type="button" onClick={() => onToggle(f.k, v.slug, v.on)} aria-pressed={v.on}
                className={`inline-flex h-8 items-center gap-1 rounded-full border px-3 text-sm transition ${v.on ? 'border-foreground bg-foreground text-background' : 'bg-background text-foreground hover:border-foreground/50'}`}>
                <span>{facetValueLabel(locale, v.label)}</span>
              </button>
            ))}
          </div>
        </fieldset>
      ))}
    </div>
  )
}

/** Low-key facet panel for search results: sidebar on large screens, one "Filters" disclosure on small screens. */
export function SearchFacetPanel({ facets, active, units, hasUnitFacet, onToggle, onClear, onUnits }: {
  facets: SearchFacetView[]; active: SearchFacetActive[]; units: 'metric' | 'imperial'; hasUnitFacet: boolean
  onToggle: (k: string, slug: string, on: boolean) => void; onClear: () => void; onUnits: (u: 'metric' | 'imperial') => void
}) {
  const { t, locale } = useI18n()
  const setUnits = (u: 'metric' | 'imperial') => {
    if (u === units) return
    document.cookie = `${COOKIE}=${u}; path=/; max-age=31536000; samesite=lax`
    onUnits(u)
  }
  if (!facets.length && !active.length) return null
  const shown = new Set(facets.flatMap(f => f.values.map(v => v.slug)))
  const otherSystem = active.filter(a => !shown.has(a.slug))
  const chips = active.map(a => (
    <button key={a.k + a.slug} type="button" onClick={() => onToggle(a.k, a.slug, true)}
      className="inline-flex h-8 shrink-0 items-center gap-1 rounded-full border border-foreground bg-foreground px-3 text-sm text-background">
      {facetChipLabel(locale, a.k, a.label)}<span aria-hidden className="text-background/70">×</span>
    </button>
  ))
  const head = (mobile: boolean) => (
    <>
      {hasUnitFacet && <UnitsToggle units={units} onChange={setUnits} />}
      {active.length > 0 && <button type="button" onClick={onClear} className={`${mobile ? 'text-sm' : 'text-xs'} text-muted-foreground underline`}>{t('clear')}</button>}
    </>
  )
  return (
    <div className="min-w-0" data-search-facets>
      <div className="lg:hidden">
        <details className="rounded-md border px-3 py-2" data-facet-sheet>
          <summary className="flex cursor-pointer list-none items-center justify-between text-sm font-medium [&::-webkit-details-marker]:hidden">
            <span>{t('uiFilters')}{active.length ? <span className="ml-1 tabular-nums text-muted-foreground">({active.length})</span> : null}</span>
          </summary>
          <div className="mt-2 flex items-center gap-2">{head(true)}</div>
          <div className="mt-3 max-h-[70vh] overflow-y-auto overscroll-contain">
            {otherSystem.length > 0 && (
              <div className="mb-3 flex flex-wrap gap-1.5">
                {otherSystem.map(a => (
                  <button key={'m-'+a.k+a.slug} type="button" onClick={() => onToggle(a.k, a.slug, true)}
                    className="inline-flex h-8 shrink-0 items-center gap-1 rounded-full border border-foreground bg-foreground px-3 text-sm text-background">
                    {facetChipLabel(locale, a.k, a.label)}<span aria-hidden className="text-background/70">×</span>
                  </button>
                ))}
              </div>
            )}
            <Groups facets={facets} onToggle={onToggle} />
          </div>
        </details>
        {active.length > 0 && <div className="-mx-4 mt-2 flex items-center gap-2 overflow-x-auto px-4 pb-1">{chips}</div>}
      </div>
      <div className="hidden lg:block">
        <div className="mb-2 flex items-center justify-between">
          <span className="text-sm font-semibold">{t('uiFilters')}</span>
          {active.length > 0 && <button type="button" onClick={onClear} className="text-xs text-muted-foreground underline">{t('clear')}</button>}
        </div>
        {hasUnitFacet && <div className="mb-3"><UnitsToggle units={units} onChange={setUnits} /></div>}
        {otherSystem.length > 0 && (
          <div className="mb-3 flex flex-wrap gap-1.5">
            {otherSystem.map(a => (
              <button key={a.k + a.slug} type="button" onClick={() => onToggle(a.k, a.slug, true)}
                className="inline-flex h-8 shrink-0 items-center gap-1 rounded-full border border-foreground bg-foreground px-3 text-sm text-background">
                {facetChipLabel(locale, a.k, a.label)}<span aria-hidden className="text-background/70">×</span>
              </button>
            ))}
          </div>
        )}
        <Groups facets={facets} onToggle={onToggle} />
      </div>
    </div>
  )
}
