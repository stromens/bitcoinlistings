'use client'
import { useEffect, useRef } from 'react'
import { usePathname } from 'next/navigation'
import { installTracking, track } from '@/lib/track-client'

/** Records one page view per route change (path only, no query string) and outbound clicks. */
export function SiteTracker() {
  const pathname = usePathname()
  const first = useRef(true)
  useEffect(() => { installTracking() }, [])
  useEffect(() => {
    if (!pathname || pathname.startsWith('/admin') || pathname.startsWith('/auth')) return
    let ref = ''
    if (first.current) {
      first.current = false
      try { ref = document.referrer || '' } catch { ref = '' }
    }
    track({ k: 'pv', p: pathname, r: ref || undefined })
  }, [pathname])
  return null
}
