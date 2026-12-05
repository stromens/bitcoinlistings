'use client'

import { Button } from '@/components/ui/button'
import { Select, SelectContent, SelectItem, SelectTrigger, SelectValue } from '@/components/ui/select'
import { X } from 'lucide-react'
import { BUSINESS_CATEGORIES } from '@/lib/constants'
import { SearchSuggest } from '@/components/search-suggest'
import { useI18n } from '@/components/i18n-provider'

interface Country {
  id: string
  name: string
  code: string
  flagUrl: string
}

export interface Filters {
  country: string
  payment: string
  category: string
  search: string
  sort: string
}

interface BusinessFiltersProps {
  countries: Country[]
  filters: Filters
  onFiltersChange: (filters: Filters) => void
  onSearchSubmit?: (v?: string) => void
  onClearFilters?: () => void
  showSearch?: boolean
  categoryLabels?: Record<string, string>
}

export function BusinessFilters({ countries, filters, onFiltersChange, onSearchSubmit, onClearFilters, showSearch = false, categoryLabels = {} }: BusinessFiltersProps) {
  const { t } = useI18n()
  const set = (key: keyof Filters, value: string) => onFiltersChange({ ...filters, [key]: value })
  const hasActive = filters.country !== 'all' || filters.payment !== 'all' || filters.category !== 'all' || filters.search.trim() !== ''

  const payBtn = (value: string, label: string) => (
    <button
      type="button"
      onClick={() => set('payment', value)}
      className={`px-3 py-1.5 text-xs sm:text-sm font-medium rounded-full transition ${
        filters.payment === value
          ? 'bg-primary text-primary-foreground shadow-sm'
          : 'text-muted-foreground hover:text-foreground hover:bg-muted'
      }`}
    >
      {label}
    </button>
  )

  return (
    <div className="space-y-3">
      {showSearch && (
        <SearchSuggest
          value={filters.search}
          onChange={(v) => set('search', v)}
          onSubmit={(v) => onSearchSubmit?.(v)}
          filters={{ country: filters.country, category: filters.category, payment: filters.payment, lightning: 'all' }}
          size="bar"
        />
      )}
      <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
        <div className="inline-flex items-center gap-0.5 self-start rounded-full border border-border bg-card p-1">
          {payBtn('all', t('allPayments'))}
          {payBtn('lightning', t('lightning'))}
          {payBtn('onchain', t('onchain'))}
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Select value={filters.category} onValueChange={(v) => set('category', v)}>
            <SelectTrigger className="w-[160px] h-10 bg-card rounded-xl">
              <SelectValue placeholder={t('category')} />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">{t('allCategories')}</SelectItem>
              {BUSINESS_CATEGORIES.map(c => (
                <SelectItem key={c} value={c}>{categoryLabels[c] || c}</SelectItem>
              ))}
            </SelectContent>
          </Select>

          <Select value={filters.country} onValueChange={(v) => set('country', v)}>
            <SelectTrigger className="w-[170px] h-10 bg-card rounded-xl">
              <SelectValue placeholder={t('country')} />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="all">{t('allCountries')}</SelectItem>
              {countries.map(c => (
                <SelectItem key={c.id} value={c.id}>{c.name}</SelectItem>
              ))}
            </SelectContent>
          </Select>

          <Select value={filters.sort} onValueChange={(v) => set('sort', v)}>
            <SelectTrigger className="w-[150px] h-10 bg-card rounded-xl">
              <SelectValue placeholder={t('sort')} />
            </SelectTrigger>
            <SelectContent>
              <SelectItem value="name">A–Z</SelectItem>
              <SelectItem value="relevance">{t('bestMatch')}</SelectItem>
              <SelectItem value="newest">{t('newest')}</SelectItem>
            </SelectContent>
          </Select>

          {hasActive && (
            <Button variant="ghost" size="sm" onClick={onClearFilters} className="h-10">
              <X className="h-4 w-4 mr-1" />
              {t('clear')}
            </Button>
          )}
        </div>
      </div>
    </div>
  )
}
