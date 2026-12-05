'use client'

import { useEffect, useState } from 'react'

type Cache = { rates: Record<string, number>; usd: number; fetchedAt: string }
let cache: Cache | null = null
let inflight: Promise<Cache | null> | null = null

export function loadRates(): Promise<Cache | null> {
  if (cache) return Promise.resolve(cache)
  if (inflight) return inflight
  inflight = fetch('/api/price')
    .then(r => r.json())
    .then(j => {
      if (!j?.usd) return null
      const rates: Record<string, number> = { USD: j.usd, ...(j.rates || {}) }
      cache = { rates, usd: j.usd, fetchedAt: j.fetchedAt }
      return cache
    })
    .catch(() => null)
    .finally(() => { inflight = null })
  return inflight
}

export function useRates() {
  const [rates, setRates] = useState<Cache | null>(cache)
  useEffect(() => {
    let alive = true
    loadRates().then(c => { if (alive) setRates(c) })
    return () => { alive = false }
  }, [])
  return rates
}
