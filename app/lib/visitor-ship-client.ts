import { SHIP_COOKIE } from '@/lib/visitor-ship'

/** Remember the visitor's own "Ships to" choice (ISO code or 'all'). Overrides the IP default on later visits. */
export function saveShipChoice(v: string) {
  try {
    const val = (v || 'all').toUpperCase() === 'ALL' ? 'all' : v.toUpperCase()
    document.cookie = `${SHIP_COOKIE}=${encodeURIComponent(val)}; path=/; max-age=31536000; samesite=lax`
  } catch { /* ignore */ }
}
