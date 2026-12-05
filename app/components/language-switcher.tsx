'use client'

import { useRouter } from 'next/navigation'
import { LANG_COOKIE, LOCALES, type LocaleId } from '@/lib/i18n/locales'
import { useI18n } from '@/components/i18n-provider'

export function LanguageSwitcher() {
  const { locale, t } = useI18n()
  const router = useRouter()

  const onChange = (next: string) => {
    const id = next as LocaleId
    const maxAge = 60 * 60 * 24 * 365
    document.cookie = `${LANG_COOKIE}=${id}; path=/; max-age=${maxAge}; SameSite=Lax`
    router.refresh()
  }

  return (
    <label className="inline-flex items-center gap-2 text-xs text-muted-foreground">
      <span className="sr-only sm:not-sr-only">{t('language')}</span>
      <select
        value={locale}
        onChange={e => onChange(e.target.value)}
        className="h-8 max-w-full min-w-0 rounded-md border border-border bg-background px-2 text-xs text-foreground"
        aria-label={t('language')}
      >
        {LOCALES.map(l => (
          <option key={l.id} value={l.id}>
            {l.native}
          </option>
        ))}
      </select>
    </label>
  )
}
