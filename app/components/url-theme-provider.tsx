
"use client"

import * as React from "react"
import { ThemeProvider as NextThemesProvider } from "next-themes"
import { type ThemeProviderProps } from "next-themes/dist/types"
import { useSearchParams } from 'next/navigation'

function URLThemeProviderInner({ children, ...props }: ThemeProviderProps) {
  const searchParams = useSearchParams()
  const [mounted, setMounted] = React.useState(false)

  // Get theme from URL parameter
  const urlTheme = searchParams.get('theme')
  
  // Determine the initial theme
  const getInitialTheme = () => {
    if (urlTheme === 'light' || urlTheme === 'dark' || urlTheme === 'dim') {
      return urlTheme
    }
    return 'system' // fallback to system preference
  }

  React.useEffect(() => {
    setMounted(true)
  }, [])

  return (
    <NextThemesProvider 
      {...props}
      defaultTheme={mounted ? getInitialTheme() : 'system'}
      forcedTheme={urlTheme === 'light' || urlTheme === 'dark' || urlTheme === 'dim' ? urlTheme : undefined}
    >
      {children}
    </NextThemesProvider>
  )
}

export function URLThemeProvider({ children, ...props }: ThemeProviderProps) {
  return (
    <React.Suspense fallback={
      <NextThemesProvider {...props} defaultTheme="system">
        {children}
      </NextThemesProvider>
    }>
      <URLThemeProviderInner {...props}>
        {children}
      </URLThemeProviderInner>
    </React.Suspense>
  )
}
