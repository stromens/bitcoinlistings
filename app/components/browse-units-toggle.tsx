'use client'

import { useRouter } from 'next/navigation'
import { useI18n } from '@/components/i18n-provider'

const COOKIE = 'bls_units'

/** Low-key m/ft style unit switch for unit-based facets. Remembers the choice in a cookie (1 year). */
export function BrowseUnitsToggle({ units }: { units: 'metric' | 'imperial' }) {
  const { t } = useI18n()
  const router = useRouter()
  const set = (u: 'metric' | 'imperial') => {
    if (u === units) return
    document.cookie = `${COOKIE}=${u}; path=/; max-age=31536000; samesite=lax`
    router.refresh()
  }
  const btn = (u: 'metric' | 'imperial', label: string) => (
    <button type="button" onClick={() => set(u)} aria-pressed={units === u}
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
