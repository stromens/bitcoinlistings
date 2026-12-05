'use client'
/** Tiny first-party stats beacon. No cookies, no storage; events are batched and sent with sendBeacon. */
type Ev = Record<string, unknown>
let queue: Ev[] = []
let timer: ReturnType<typeof setTimeout> | null = null

function skip(): boolean {
  if (typeof window === 'undefined') return true
  const n = navigator as any
  if (n.webdriver) return true
  if (n.doNotTrack === '1' || (window as any).doNotTrack === '1') return true
  return false
}

function flush() {
  if (timer) { clearTimeout(timer); timer = null }
  if (!queue.length) return
  const batch = queue.slice(0, 25)
  queue = queue.slice(25)
  try {
    const body = JSON.stringify(batch)
    const ok = typeof navigator.sendBeacon === 'function' && navigator.sendBeacon('/api/t', new Blob([body], { type: 'text/plain' }))
    if (!ok) fetch('/api/t', { method: 'POST', body, keepalive: true, headers: { 'Content-Type': 'text/plain' } }).catch(() => {})
  } catch { /* never break the page */ }
  if (queue.length) flush()
}

// Events go out almost at once (150 ms lets a page view and its search share one request);
// unload-time beacons proved unreliable, so nothing waits for pagehide.
export function track(ev: Ev, now = false) {
  if (skip()) return
  queue.push(ev)
  if (now || queue.length >= 10) { flush(); return }
  if (!timer) timer = setTimeout(flush, 150)
}

let lastSearch = ''
export function trackSearch(q: string, total: number) {
  const key = `${q.trim().toLowerCase()}|${total}`
  if (!q.trim() || key === lastSearch) return
  lastSearch = key
  track({ k: 's', q: q.trim(), n: total, p: location.pathname })
}

let installed = false
export function installTracking() {
  if (installed || typeof window === 'undefined') return
  installed = true
  const onHide = () => { if (document.visibilityState === 'hidden') flush() }
  document.addEventListener('visibilitychange', onHide)
  window.addEventListener('pagehide', flush)
  const onClick = (e: Event) => {
    try {
      const a = (e.target as Element | null)?.closest?.('a[href]') as HTMLAnchorElement | null
      if (!a) return
      const href = a.href
      if (!/^https?:/i.test(href)) return
      if (new URL(href).host === location.host) return
      const box = a.closest('[data-bl-shop]') as HTMLElement | null
      const rel = (a.getAttribute('rel') || '').toLowerCase()
      const title = box?.dataset.blProduct || a.getAttribute('aria-label') || (a.textContent || '').trim()
      track({ k: 'c', u: href, sh: box?.dataset.blShop || undefined, t: title.slice(0, 200) || undefined, a: rel.includes('sponsored'), p: location.pathname }, true)
    } catch { /* ignore */ }
  }
  document.addEventListener('click', onClick, true)
  document.addEventListener('auxclick', onClick, true)
}
