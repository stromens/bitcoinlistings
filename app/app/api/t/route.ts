import { NextRequest } from 'next/server'
import { TRACKING_ON, isBotUA, visitorHash, insertEvents, type StatEvent } from '@/lib/stats-db'
import { isProdHostname } from '@/lib/site-host'
import { hostOf } from '@/lib/affiliates'
import { DOCS } from '@/lib/listings'

export const dynamic = 'force-dynamic'
export const runtime = 'nodejs'

const done = () => new Response(null, { status: 204, headers: { 'Cache-Control': 'no-store' } })
const s = (v: unknown, max: number): string | null => {
  if (typeof v !== 'string') return null
  const t = v.trim().replace(/[\u0000-\u001f]/g, ' ')
  return t ? t.slice(0, max) : null
}

let hostMap: Map<string, string> | null = null
function shopForUrl(url: string): string | null {
  if (!hostMap) {
    hostMap = new Map()
    for (const d of DOCS as any[]) {
      for (const u of [d.website, d.base]) {
        const h = hostOf(u || '')
        if (h && !hostMap.has(h)) hostMap.set(h, d.id)
      }
    }
  }
  const h = hostOf(url)
  if (!h) return null
  if (hostMap.has(h)) return hostMap.get(h)!
  const parts = h.split('.')
  for (let i = 1; i < parts.length - 1; i++) {
    const p = parts.slice(i).join('.')
    if (hostMap.has(p)) return hostMap.get(p)!
  }
  return null
}

export async function POST(req: NextRequest) {
  try {
    if (!TRACKING_ON) return done()
    const host = (req.headers.get('host') || '').toLowerCase().split(':')[0]
    if (!isProdHostname(host)) return done() // test copy has no DB: accept and drop
    const ua = req.headers.get('user-agent') || ''
    if (isBotUA(ua)) return done()
    const text = (await req.text()).slice(0, 20000)
    let body: any
    try { body = JSON.parse(text) } catch { return done() }
    const list: any[] = Array.isArray(body) ? body : Array.isArray(body?.e) ? body.e : [body]
    const ip = (req.headers.get('x-forwarded-for') || '').split(',')[0].trim() || req.headers.get('x-real-ip') || ''
    const visitor = visitorHash(ip, ua)
    const country = s(req.headers.get('x-vercel-ip-country'), 2)
    const evs: StatEvent[] = []
    for (const e of list.slice(0, 25)) {
      if (!e || typeof e !== 'object') continue
      if (e.k === 'pv') {
        const path = s(e.p, 300)
        if (!path || !path.startsWith('/') || path.startsWith('/admin') || path.startsWith('/auth') || path.startsWith('/api')) continue
        let ref = s(e.r, 200)
        if (ref) { ref = hostOf(ref) || null; if (ref && (ref === 'bitcoinlistings.org' || ref.endsWith('.vercel.app'))) ref = null }
        evs.push({ kind: 'pv', visitor, path, ref, country })
      } else if (e.k === 's') {
        const q = s(e.q, 120)
        const n = Number.isFinite(Number(e.n)) ? Math.max(0, Math.min(1e9, Math.floor(Number(e.n)))) : null
        if (q) evs.push({ kind: 'search', visitor, q: q.toLowerCase(), n, path: s(e.p, 300), country })
      } else if (e.k === 'c') {
        const url = s(e.u, 600)
        if (!url || !/^https?:\/\//i.test(url)) continue
        const shop = s(e.sh, 40) || shopForUrl(url)
        evs.push({ kind: 'click', visitor, url, shop, product: s(e.t, 200), aff: e.a === true, path: s(e.p, 300), country })
      }
    }
    if (evs.length) await insertEvents(evs)
  } catch (err) {
    console.error('stats beacon failed', (err as Error)?.message)
  }
  return done()
}

/** Health check for deploy scripts: says only whether tracking is on and whether any event was stored in the last 15 minutes. */
export async function GET(req: NextRequest) {
  const host = (req.headers.get('host') || '').toLowerCase().split(':')[0]
  const h = { 'Cache-Control': 'no-store' }
  if (!isProdHostname(host)) return Response.json({ ok: true, tracking: TRACKING_ON, storage: false }, { headers: h })
  try {
    const { prisma } = await import('@/lib/db')
    const { ensureStatsTable } = await import('@/lib/stats-db')
    await ensureStatsTable()
    const r = await prisma.$queryRawUnsafe<any[]>(`SELECT EXISTS (SELECT 1 FROM site_events WHERE ts > now() - interval '15 minutes') AS recent`)
    return Response.json({ ok: true, tracking: TRACKING_ON, storage: true, recent: !!r?.[0]?.recent }, { headers: h })
  } catch {
    return Response.json({ ok: false, tracking: TRACKING_ON, storage: false }, { headers: h })
  }
}
