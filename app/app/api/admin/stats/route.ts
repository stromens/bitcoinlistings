import { NextRequest, NextResponse } from 'next/server'
import { getServerSession } from 'next-auth/next'
import { authOptions } from '@/lib/auth'
import { prisma } from '@/lib/db'
import { ensureStatsTable, TRACKING_ON } from '@/lib/stats-db'
import { DOCS, INDEX_META, directoryStats, getDoc, shopsAddedStats } from '@/lib/listings'
import { loadMeta } from '@/lib/search/product-store'
import { getGiftMeta, giftDataReady } from '@/lib/giftcards'
import { shopPath } from '@/lib/shop-slug'
import freshnessData from '@/data/shop_freshness.json'

export const dynamic = 'force-dynamic'
export const runtime = 'nodejs'

const TZ = 'Europe/Stockholm'
const num = (v: unknown) => (typeof v === 'bigint' ? Number(v) : Number(v ?? 0))
const rows = (r: any[]): any[] => r.map(o => Object.fromEntries(Object.entries(o).map(([k, v]) => [k, typeof v === 'bigint' ? Number(v) : v])))

// Per-shop freshness, written by tools/shop_freshness.py after every pipeline pass and baked
// into the build (no DB load). Flagged shops get their /shop page and own site.
function freshnessView() {
  const f = freshnessData as any
  if (!f || !f.buckets) return null
  return {
    generatedAt: f.generatedAt || null,
    shopsWithProducts: f.shopsWithProducts ?? null,
    products: f.products ?? null,
    buckets: f.buckets,
    flagged: f.flagged ?? 0,
    byFlag: f.byFlag || {},
    pricedShare: f.pricedShare ?? null,
    stockShare: f.stockShare ?? null,
    thresholds: f.thresholds || {},
    flaggedShops: ((f.flaggedShops || []) as any[]).map(r => {
      const d = getDoc(r.id) as any
      return {
        id: r.id, name: r.name, products: r.products, fetchedAt: r.fetchedAt, flags: r.flags || [], reasons: r.reasons || [],
        hidden: !!r.hidden, shopSite: (d?.website || r.site || null), shopPage: d ? shopPath(d.id) : (r.slug ? `/shop/${r.slug}` : null),
      }
    }),
  }
}

async function siteData() {
  const dir = directoryStats()
  let products: number | null = null
  let indexBuiltAt: string | null = INDEX_META.builtAt || null
  try { const m = await loadMeta(); products = m.productCount; indexBuiltAt = (m as any).builtAt || indexBuiltAt } catch { /* ignore */ }
  let giftCards: number | null = null
  let giftBrands: number | null = null
  let giftUpdatedAt: string | null = null
  try { if (giftDataReady()) { const g = getGiftMeta(); giftCards = g.cardCount; giftBrands = g.uniqueBrands; giftUpdatedAt = g.generatedAt || null } } catch { /* ignore */ }
  return {
    shopsLive: DOCS.length,
    shopsLightning: dir.lightning,
    shopsOnchain: dir.onchain,
    products,
    giftCards,
    giftBrands,
    indexBuiltAt,
    giftUpdatedAt,
    builtAt: process.env.BLS_BUILT_AT || null,
    deploymentId: process.env.VERCEL_DEPLOYMENT_ID || null,
  }
}

export async function GET(request: NextRequest) {
  const session = await getServerSession(authOptions)
  if (!session?.user?.email) return NextResponse.json({ error: 'Unauthorized' }, { status: 401 })
  const me = await prisma.user.findUnique({ where: { email: session.user.email }, select: { role: true } })
  if (!me || me.role !== 'admin') return NextResponse.json({ error: 'Admin access required' }, { status: 403 })

  const daysParam = parseInt(new URL(request.url).searchParams.get('days') || '30')
  const days = [1, 7, 30, 90].includes(daysParam) ? daysParam : 30
  const site = await siteData()
  try {
    await ensureStatsTable()
    // Window start = midnight Stockholm, (days-1) days ago.
    const since = `((date_trunc('day', now() AT TIME ZONE '${TZ}') - interval '${days - 1} days') AT TIME ZONE '${TZ}')`
    const since30 = `((date_trunc('day', now() AT TIME ZONE '${TZ}') - interval '29 days') AT TIME ZONE '${TZ}')`
    const q = (sql: string) => prisma.$queryRawUnsafe<any[]>(sql)
    const [daily, firstEvent, pages, refs, countries, searches, zero, clickShops, clickProducts, kinds] = await Promise.all([
      q(`SELECT to_char((ts AT TIME ZONE '${TZ}')::date, 'YYYY-MM-DD') AS day,
                count(*) FILTER (WHERE kind='pv') AS views,
                count(DISTINCT visitor) FILTER (WHERE kind='pv') AS visitors,
                count(*) FILTER (WHERE kind='search') AS searches,
                count(*) FILTER (WHERE kind='click') AS clicks
         FROM site_events WHERE ts >= ${since30} GROUP BY 1 ORDER BY 1`),
      q(`SELECT min(ts) AS first FROM site_events`),
      q(`SELECT path, count(*) AS views, count(DISTINCT visitor) AS visitors FROM site_events WHERE kind='pv' AND ts >= ${since} GROUP BY path ORDER BY views DESC LIMIT 25`),
      q(`SELECT ref, count(*) AS views FROM site_events WHERE kind='pv' AND ref IS NOT NULL AND ts >= ${since} GROUP BY ref ORDER BY views DESC LIMIT 20`),
      q(`SELECT coalesce(country,'??') AS country, count(*) AS views, count(DISTINCT visitor) AS visitors FROM site_events WHERE kind='pv' AND ts >= ${since} GROUP BY 1 ORDER BY views DESC LIMIT 25`),
      q(`SELECT q, count(*) AS count, count(DISTINCT visitor) AS visitors, (array_agg(n ORDER BY ts DESC))[1] AS results FROM site_events WHERE kind='search' AND ts >= ${since} GROUP BY q ORDER BY count DESC LIMIT 30`),
      q(`SELECT q, count(*) AS count, max(ts) AS last FROM site_events WHERE kind='search' AND n = 0 AND ts >= ${since} GROUP BY q ORDER BY count DESC, last DESC LIMIT 30`),
      q(`SELECT shop, count(*) AS clicks, count(*) FILTER (WHERE aff) AS affiliate, count(DISTINCT visitor) AS visitors FROM site_events WHERE kind='click' AND ts >= ${since} GROUP BY shop ORDER BY clicks DESC LIMIT 30`),
      q(`SELECT shop, product, count(*) AS clicks, bool_or(aff) AS affiliate, (array_agg(url ORDER BY ts DESC))[1] AS url FROM site_events WHERE kind='click' AND ts >= ${since} AND product IS NOT NULL GROUP BY shop, product ORDER BY clicks DESC LIMIT 30`),
      q(`SELECT kind, count(*) AS n FROM site_events WHERE ts >= ${since} GROUP BY kind`),
    ])
    const today = new Intl.DateTimeFormat('sv-SE', { timeZone: TZ }).format(new Date())
    const dayRows = rows(daily)
    const sumSince = (n: number) => {
      const cut = new Date(Date.now() - (n - 1) * 86400000)
      const cutDay = new Intl.DateTimeFormat('sv-SE', { timeZone: TZ }).format(cut)
      const sel = dayRows.filter(r => r.day >= cutDay)
      return { views: sel.reduce((a, r) => a + num(r.views), 0), visitors: sel.reduce((a, r) => a + num(r.visitors), 0), searches: sel.reduce((a, r) => a + num(r.searches), 0), clicks: sel.reduce((a, r) => a + num(r.clicks), 0) }
    }
    const shopInfo = (id: string | null) => {
      const d = id ? getDoc(id) : undefined
      return d ? { shopName: (d as any).name, shopPage: shopPath(d.id), shopSite: (d as any).website || null } : { shopName: id || '(unknown)', shopPage: null, shopSite: null }
    }
    const k = Object.fromEntries(rows(kinds).map(r => [r.kind, num(r.n)]))
    return NextResponse.json({
      ok: true,
      tracking: TRACKING_ON,
      timezone: TZ,
      days,
      today,
      trackingSince: firstEvent?.[0]?.first || null,
      totals: { today: sumSince(1), d7: sumSince(7), d30: sumSince(30) },
      daily: dayRows,
      windowCounts: { views: k.pv || 0, searches: k.search || 0, clicks: k.click || 0 },
      topPages: rows(pages),
      referrers: rows(refs),
      countries: rows(countries),
      topSearches: rows(searches),
      zeroResultSearches: rows(zero),
      clicksByShop: rows(clickShops).map(r => ({ ...r, ...shopInfo(r.shop) })),
      clicksByProduct: rows(clickProducts).map(r => ({ ...r, ...shopInfo(r.shop) })),
      site,
      shopsAdded: shopsAddedStats(),
      freshness: freshnessView(),
    }, { headers: { 'Cache-Control': 'no-store' } })
  } catch (err) {
    return NextResponse.json({ ok: false, error: 'Stats storage unavailable: ' + ((err as Error)?.message || 'unknown').slice(0, 200), site, shopsAdded: shopsAddedStats(), freshness: freshnessView() }, { status: 200, headers: { 'Cache-Control': 'no-store' } })
  }
}
