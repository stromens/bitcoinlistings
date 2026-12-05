
'use client'

import { SessionProvider } from 'next-auth/react'
import { URLThemeProvider } from '@/components/url-theme-provider'
import { Toaster } from '@/components/ui/toaster'
import { I18nProvider } from '@/components/i18n-provider'
import type { LocaleId } from '@/lib/i18n/locales'
import { SiteTracker } from '@/components/site-tracker'

export function Providers({ children, locale }: { children: React.ReactNode; locale: LocaleId }) {
  return (
    <SessionProvider>
      <I18nProvider locale={locale}>
      <URLThemeProvider
        attribute="class"
        defaultTheme="system"
        enableSystem
        disableTransitionOnChange
      >
        {children}
        <Toaster />
        <SiteTracker />
      </URLThemeProvider>
      </I18nProvider>
    </SessionProvider>
  )
}
