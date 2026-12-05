'use client'
import Link from 'next/link'
import { SearchX } from 'lucide-react'
import { useI18n } from '@/components/i18n-provider'

/** Centered low-key empty state for product grids (browse, search, shop): icon, "No results", short hint, Clear filters. */
export function EmptyResults({ clearHref, onClear, showClear = true }: { clearHref?: string; onClear?: () => void; showClear?: boolean }) {
  const { t } = useI18n()
  const btn = 'mt-4 inline-flex h-9 items-center rounded-md border border-border bg-card px-4 text-sm text-foreground hover:border-primary/40'
  return (
    <div className="flex flex-col items-center justify-center px-4 py-16 text-center" data-empty-results role="status">
      <SearchX className="h-10 w-10 text-muted-foreground/60" aria-hidden="true" strokeWidth={1.5} />
      <p className="mt-3 text-base font-medium text-foreground">{t('noResults')}</p>
      <p className="mt-1 text-sm text-muted-foreground">{t('noResultsHint')}</p>
      {showClear && (clearHref
        ? <Link href={clearHref} className={btn}>{t('clearFilters')}</Link>
        : onClear ? <button type="button" onClick={onClear} className={btn}>{t('clearFilters')}</button> : null)}
    </div>
  )
}
