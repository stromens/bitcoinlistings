
"use client"

import { useTheme } from 'next-themes'
import { useRouter, useSearchParams, usePathname } from 'next/navigation'
import { useCallback, Suspense } from 'react'

function useURLThemeInner() {
  const { theme, setTheme, resolvedTheme } = useTheme()
  const router = useRouter()
  const searchParams = useSearchParams()
  const pathname = usePathname()

  const setThemeWithURL = useCallback((newTheme: string) => {
    // Create new URL search params
    const params = new URLSearchParams(searchParams.toString())
    
    if (newTheme === 'system') {
      // Remove theme param for system theme
      params.delete('theme')
    } else {
      // Set theme param for light/dark/dim
      params.set('theme', newTheme)
    }

    // Build new URL
    const newURL = params.toString() ? `${pathname}?${params.toString()}` : pathname
    
    // Update URL without causing a page reload
    router.replace(newURL, { scroll: false })
    
    // Set the theme
    setTheme(newTheme)
  }, [searchParams, pathname, router, setTheme])

  const toggleTheme = useCallback(() => {
    const newTheme = resolvedTheme === 'dark' ? 'light' : 'dark'
    setThemeWithURL(newTheme)
  }, [resolvedTheme, setThemeWithURL])

  return {
    theme,
    resolvedTheme,
    setTheme: setThemeWithURL,
    toggleTheme
  }
}

export function useURLTheme() {
  const { theme, setTheme, resolvedTheme } = useTheme()
  
  const fallbackToggle = useCallback(() => {
    const newTheme = resolvedTheme === 'dark' ? 'light' : 'dark'
    setTheme(newTheme)
  }, [resolvedTheme, setTheme])

  try {
    return useURLThemeInner()
  } catch (error) {
    // Fallback for when used outside Suspense boundary
    return {
      theme,
      resolvedTheme,
      setTheme,
      toggleTheme: fallbackToggle
    }
  }
}
