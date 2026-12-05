'use client'

import { useCallback, useEffect, useLayoutEffect, useRef, useState } from 'react'
import { Loader2 } from 'lucide-react'
import { useI18n } from '@/components/i18n-provider'

/** After this many automatic loads a plain button takes over, so the footer stays reachable on huge categories. */
const AUTO_LIMIT = 10

/**
 * Infinite scroll for server-rendered product grids (browse, buy). The next ?page=N URL of the same route is
 * fetched, the cards (the exact server-rendered markup) are lifted out of its [data-infinite-grid] and appended
 * below the static grid. The ?page=N routes keep rendering server-side, and the sentinel carries plain
 * prev/next links (visually hidden) so crawlers still reach every product.
 */

type Chunk = { html: string }
type Saved = { chunks: string[]; next: string | null; y: number }

let lastPop = 0
const useIsoLayoutEffect = typeof window !== 'undefined' ? useLayoutEffect : useEffect
if (typeof window !== 'undefined') window.addEventListener('popstate', () => { lastPop = Date.now() })

const cardKey = (a: Element) => (a.getAttribute('data-bl-shop') || '') + '|' + (a.querySelector('a[href]')?.getAttribute('href') || a.getAttribute('data-bl-product') || '')
const storeKey = () => 'blinf:' + location.pathname + location.search

export function InfiniteMore({ nextHref, prevHref }: { nextHref: string | null; prevHref?: string | null }) {
  const [chunks, setChunks] = useState<Chunk[]>([])
  const [next, setNext] = useState<string | null>(nextHref)
  const [loading, setLoading] = useState(false)
  const [fails, setFails] = useState(0)
  const [auto, setAuto] = useState(0)
  const { t } = useI18n()
  const sentinel = useRef<HTMLDivElement>(null)
  const seen = useRef<Set<string> | null>(null)
  const yRef = useRef(0)
  const keyRef = useRef('')

  const seenSet = () => {
    if (!seen.current) {
      const s = new Set<string>()
      document.querySelectorAll('[data-infinite-grid] article[data-bl-product]').forEach(a => s.add(cardKey(a)))
      seen.current = s
    }
    return seen.current
  }

  // restore what was loaded (and the scroll position) when coming back via history navigation
  useIsoLayoutEffect(() => {
    keyRef.current = storeKey()
    const nav = (performance.getEntriesByType('navigation')[0] as PerformanceNavigationTiming | undefined)?.type
    const back = nav === 'back_forward' || Date.now() - lastPop < 3000
    let saved: Saved | null = null
    try { saved = JSON.parse(sessionStorage.getItem(storeKey()) || 'null') } catch { saved = null }
    if (!back || !saved || !Array.isArray(saved.chunks) || !saved.chunks.length) {
      try { sessionStorage.removeItem(storeKey()) } catch {}
      return
    }
    const s = seenSet()
    const tmp = document.createElement('div')
    saved.chunks.forEach(h => { tmp.innerHTML = h; tmp.querySelectorAll('article[data-bl-product]').forEach(a => s.add(cardKey(a))) })
    setChunks(saved.chunks.map(html => ({ html })))
    setNext(saved.next)
    const y = saved.y || 0
    let tries = 0
    const go = () => { window.scrollTo(0, y); if (Math.abs(window.scrollY - y) > 4 && ++tries < 12) setTimeout(go, 80) }
    requestAnimationFrame(go)
  }, [])

  useEffect(() => {
    const onScroll = () => { yRef.current = window.scrollY }
    const save = () => {
      try {
        if (chunksRef.current.length) sessionStorage.setItem(keyRef.current || storeKey(), JSON.stringify({ chunks: chunksRef.current.map(c => c.html), next: nextRef.current, y: yRef.current } satisfies Saved))
      } catch {}
    }
    window.addEventListener('scroll', onScroll, { passive: true })
    window.addEventListener('pagehide', save)
    return () => { window.removeEventListener('scroll', onScroll); window.removeEventListener('pagehide', save); save() }
  }, [])
  const chunksRef = useRef<Chunk[]>([])
  const nextRef = useRef<string | null>(next)
  chunksRef.current = chunks
  nextRef.current = next

  const load = useCallback(async (href: string) => {
    setLoading(true)
    try {
      const r = await fetch(href, { headers: { Accept: 'text/html' }, credentials: 'same-origin' })
      if (!r.ok) throw new Error(String(r.status))
      const doc = new DOMParser().parseFromString(await r.text(), 'text/html')
      const grid = doc.querySelector('[data-infinite-grid]')
      const s = seenSet()
      const fresh: string[] = []
      grid?.querySelectorAll('article[data-bl-product]').forEach(a => {
        const k = cardKey(a)
        if (s.has(k)) return
        s.add(k)
        fresh.push(a.outerHTML)
      })
      const n = doc.querySelector('[data-infinite-sentinel]')?.getAttribute('data-next') || null
      setAuto(a => a + 1)
      if (fresh.length) setChunks(prev => [...prev, { html: fresh.join('') }])
      setNext(n && n !== href ? n : null)
      setFails(0)
    } catch {
      setFails(f => f + 1)
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => {
    if (!next || loading || fails >= 3 || auto >= AUTO_LIMIT) return
    const el = sentinel.current
    if (!el) return
    let timer: ReturnType<typeof setTimeout> | undefined
    const io = new IntersectionObserver(entries => {
      if (!entries.some(e => e.isIntersecting)) return
      io.disconnect()
      if (fails > 0) timer = setTimeout(() => load(next), 1500 * fails)
      else load(next)
    }, { rootMargin: '1400px 0px' })
    io.observe(el)
    return () => { io.disconnect(); if (timer) clearTimeout(timer) }
  }, [next, loading, fails, auto, load, chunks.length])

  return (
    <>
      {chunks.map((c, i) => (
        <div key={i} className="mt-3 sm:mt-4 grid grid-cols-2 md:grid-cols-3 lg:grid-cols-4 gap-3 sm:gap-4" dangerouslySetInnerHTML={{ __html: c.html }} />
      ))}
      <div ref={sentinel} data-infinite-sentinel="" data-next={next || undefined} className={next ? 'flex justify-center py-8 min-h-[4.5rem]' : undefined}>
        {!loading && next && auto >= AUTO_LIMIT && (
          <button type="button" onClick={() => { setAuto(0); load(next) }} className="h-9 rounded-md border px-4 text-sm text-muted-foreground hover:text-foreground">{t('loadMore')}</button>
        )}
        {loading && <Loader2 className="h-6 w-6 animate-spin text-primary" aria-hidden="true" />}
        {prevHref && chunks.length === 0 && <a href={prevHref} rel="prev" tabIndex={-1} className="sr-only">←</a>}
        {next && <a href={next} rel="next" tabIndex={-1} className="sr-only">→</a>}
      </div>
    </>
  )
}
