import { NextRequest, NextResponse } from 'next/server'

/** Best-effort per-IP sliding-window limiter for the public Flights/Hotels APIs (in-memory, per server instance).
 *  Responses are also CDN-cached (s-maxage), so identical searches never reach the function or the upstream APIs. */
const hits = new Map<string, number[]>()
let lastSweep = 0

export function clientIp(req: NextRequest): string {
  const xf = (req.headers.get('x-forwarded-for') || '').split(',')[0].trim()
  return xf || req.headers.get('x-real-ip') || 'unknown'
}

/** Returns seconds to wait when the caller is over the limit, otherwise 0. */
export function overLimit(bucket: string, ip: string, max: number, windowMs: number): number {
  const now = Date.now()
  if (now - lastSweep > 60_000) {
    lastSweep = now
    hits.forEach((v, k) => { if (!v.length || now - v[v.length - 1] > 5 * 60_000) hits.delete(k) })
    if (hits.size > 5000) hits.clear()
  }
  const key = bucket + '|' + ip
  const arr = (hits.get(key) || []).filter(t => now - t < windowMs)
  if (arr.length >= max) {
    hits.set(key, arr)
    return Math.max(1, Math.ceil((windowMs - (now - arr[0])) / 1000))
  }
  arr.push(now)
  hits.set(key, arr)
  return 0
}

export function busyResponse(retryAfter: number, extra: Record<string, unknown> = {}): NextResponse {
  return NextResponse.json({ enabled: true, ok: false, error: 'busy', retryAfter, ...extra }, { status: 429, headers: { 'Retry-After': String(retryAfter), 'Cache-Control': 'no-store' } })
}

/** Global cap on uncached upstream searches per instance (protects the shared Travala token). */
export function globalOver(bucket: string, max: number, windowMs: number): number {
  return overLimit(bucket, 'global', max, windowMs)
}
