'use client'

import { createContext, useContext, useMemo } from 'react'
import { DEFAULT_LOCALE, type LocaleId } from '@/lib/i18n/locales'
import { makeT, type MessageKey, type TVars } from '@/lib/i18n/t'

type Ctx = {
  locale: LocaleId
  t: (key: MessageKey, vars?: TVars) => string
}

const I18nContext = createContext<Ctx>({ locale: DEFAULT_LOCALE, t: makeT(DEFAULT_LOCALE) })

export function I18nProvider({ locale, children }: { locale: LocaleId; children: React.ReactNode }) {
  const value = useMemo<Ctx>(() => ({ locale, t: makeT(locale) }), [locale])
  return <I18nContext.Provider value={value}>{children}</I18nContext.Provider>
}

export function useI18n() {
  return useContext(I18nContext)
}
