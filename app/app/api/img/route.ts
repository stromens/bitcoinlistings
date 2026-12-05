import { NextRequest } from 'next/server'
import { DOCS } from '@/lib/listings'

export const runtime = 'nodejs'

/** Image pass-through for product photos whose shop blocks hotlinking. Only hosts that appear in the
 *  index (shop sites and the image URLs they publish) are allowed, so this is not an open proxy. */
const UA = 'Mozilla/5.0 (iPhone; CPU iPhone OS 17_0 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.0 Mobile/15E148 Safari/604.1'
const MAX_BYTES = 6 * 1024 * 1024
const TIMEOUT_MS = 4000

function hostOf(u?: string): string {
  if (!u) return ''
  try { return new URL(u).hostname.toLowerCase().replace(/^www\./, '') } catch { return '' }
}

let HOSTS: Set<string> | null = null
function allowedHosts(): Set<string> {
  if (HOSTS) return HOSTS
  const s = new Set<string>()
  for (const d of DOCS as any[]) {
    for (const u of [d.base, d.website, d.imgp]) { const h = hostOf(u); if (h) s.add(h) }
    if (!d.imgp && Array.isArray(d.cati)) for (const c of d.cati) { if (c && /^https?:\/\//.test(c)) { const h = hostOf(c); if (h) s.add(h) } }
  }
  HOSTS = s
  return s
}

function isAllowed(host: string): boolean {
  const h = host.toLowerCase().replace(/^www\./, '')
  const s = allowedHosts()
  if (s.has(h)) return true
  // sub-domains of a listed shop (cdn.shop.com, img.shop.com)
  const parts = h.split('.')
  for (let i = 1; i < parts.length - 1; i++) if (s.has(parts.slice(i).join('.'))) return true
  return false
}

function fail(status: number) {
  return new Response(null, { status, headers: { 'Cache-Control': 'public, max-age=600, s-maxage=3600' } })
}

// Negative cache (2026-12-04): remember URLs/hosts that just failed (blocked, dead, challenge, timeout) so repeat
// requests fail immediately instead of waiting on the upstream again. Per-process memory only.
const NEG_URL_MS = 30 * 60 * 1000
const NEG_HOST_MS = 10 * 60 * 1000
const NEG_MAX = 5000
const negUrl = new Map<string, { until: number; status: number }>()
const negHost = new Map<string, { until: number; status: number; n: number }>()
// Image hosts verified blocked/dead on 2026-12-04 (Cloudflare challenge, 403 hotlink block, self-signed TLS, bot wall):
// fail immediately without contacting them.
const KNOWN_BAD_HOSTS = new Set(['bitcoin-shop.si', 'biodegradablelife.co.uk', 'thebbqexperts.co.uk', 'combipower.nl', 'scorevivo.com',
  'janneterink.nl', 'drivewaytyres.co.za', 'www.strongfirst.cz', 'www.kb5.cz', 'www.bramleigh.co.za'])

function negGet(url: string, host: string): number {
  const now = Date.now()
  const u = negUrl.get(url)
  if (u) { if (u.until > now) return u.status; negUrl.delete(url) }
  const h = negHost.get(host)
  if (h) { if (h.until > now && h.n >= 3) return h.status; if (h.until <= now) negHost.delete(host) }
  return 0
}
function negPut(url: string, host: string, status: number) {
  const now = Date.now()
  if (negUrl.size >= NEG_MAX) { const k = negUrl.keys().next().value; if (k !== undefined) negUrl.delete(k) }
  negUrl.set(url, { until: now + NEG_URL_MS, status })
  const h = negHost.get(host)
  if (h && h.until > now) { h.n += 1; h.status = status } else negHost.set(host, { until: now + NEG_HOST_MS, status, n: 1 })
}
function negClear(url: string, host: string) {
  negUrl.delete(url)
  negHost.delete(host)
}

export async function GET(req: NextRequest) {
  const raw = req.nextUrl.searchParams.get('u') || ''
  let url: URL
  try { url = new URL(raw) } catch { return fail(400) }
  if (!/^https?:$/.test(url.protocol) || !isAllowed(url.hostname)) return fail(403)
  const host = url.hostname.toLowerCase()
  if (KNOWN_BAD_HOSTS.has(host)) return fail(502)
  const cached = negGet(url.toString(), host)
  if (cached) return fail(cached)
  const ctl = new AbortController()
  const t = setTimeout(() => ctl.abort(), TIMEOUT_MS)
  try {
    let r = await fetch(url.toString(), {
      headers: { 'User-Agent': UA, Accept: 'image/avif,image/webp,image/apng,image/*,*/*;q=0.8', 'Accept-Language': 'en' },
      redirect: 'follow', signal: ctl.signal, cache: 'no-store',
    })
    const challenged = (r.headers.get('cf-mitigated') || '').toLowerCase() === 'challenge'
    // some shops still answer http-only images on https; try the http variant once (not for bot challenges / blocks)
    if (!r.ok && !challenged && r.status !== 403 && url.protocol === 'https:') {
      const alt = new URL(url.toString()); alt.protocol = 'http:'
      try { const r2 = await fetch(alt.toString(), { headers: { 'User-Agent': UA, Accept: 'image/*' }, redirect: 'follow', signal: ctl.signal, cache: 'no-store' }); if (r2.ok) r = r2 } catch {}
    }
    const ct = (r.headers.get('content-type') || '').toLowerCase()
    if (!r.ok || !ct.startsWith('image/') || ct.includes('svg')) {
      const st = r.ok ? 415 : 502
      negPut(url.toString(), host, st)
      return fail(st)
    }
    const len = Number(r.headers.get('content-length') || 0)
    if (len > MAX_BYTES) return fail(413)
    const buf = await r.arrayBuffer()
    if (buf.byteLength > MAX_BYTES || buf.byteLength < 100) { negPut(url.toString(), host, 502); return fail(502) }
    negClear(url.toString(), host)
    return new Response(buf, {
      status: 200,
      headers: {
        'Content-Type': ct,
        'Cache-Control': 'public, max-age=86400, s-maxage=604800, stale-while-revalidate=86400',
        'X-Content-Type-Options': 'nosniff',
        'Content-Security-Policy': "default-src 'none'",
      },
    })
  } catch {
    negPut(url.toString(), host, 504)
    return fail(504)
  } finally {
    clearTimeout(t)
  }
}
