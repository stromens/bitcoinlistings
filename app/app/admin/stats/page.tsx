'use client'

import { useSession, signIn } from 'next-auth/react'
import { useEffect, useState } from 'react'
import Link from 'next/link'
import { Header } from '@/components/header'
import { Button } from '@/components/ui/button'
import { Card, CardContent, CardHeader, CardTitle, CardDescription } from '@/components/ui/card'
import { Loader2, ArrowLeft, RefreshCw } from 'lucide-react'
import { fmtDateTime, fmtDay } from '@/lib/format-date'
import { findCountryMapping } from '@/lib/country-mapping'
import { ResponsiveContainer, BarChart, Bar, XAxis, YAxis, Tooltip, CartesianGrid, Legend } from 'recharts'

type Any = Record<string, any>
const nf = new Intl.NumberFormat('en-US')
const n = (v: any) => (v == null ? '–' : nf.format(Number(v)))
const when = (iso?: string | null) => fmtDateTime(iso)

function Table({ cols, rows, empty }: { cols: { key: string; label: string; render?: (r: Any) => React.ReactNode; right?: boolean; wrap?: boolean }[]; rows: Any[]; empty?: string }) {
  if (!rows?.length) return <p className="text-sm text-muted-foreground">{empty || 'No data yet.'}</p>
  return (
    <div className="overflow-x-auto">
      <table className="w-full text-sm">
        <thead>
          <tr className="border-b text-left text-muted-foreground">
            {cols.map(c => <th key={c.key} className={`py-1.5 pr-3 font-medium ${c.right ? 'text-right whitespace-nowrap w-[1%]' : ''}`}>{c.label}</th>)}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i} className="border-b border-border/50 last:border-0">
              {cols.map(c => <td key={c.key} className={`py-1.5 pr-3 align-top ${c.right ? 'text-right tabular-nums whitespace-nowrap w-[1%]' : c.wrap ? 'break-words whitespace-normal' : 'break-all'}`}>{c.render ? c.render(r) : c.right ? n(r[c.key]) : String(r[c.key] ?? '')}</td>)}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function Stat({ label, value, sub }: { label: string; value: React.ReactNode; sub?: string }) {
  return (
    <Card>
      <CardHeader className="pb-1"><CardDescription>{label}</CardDescription></CardHeader>
      <CardContent><div className="text-2xl font-bold tabular-nums">{value}</div>{sub && <p className="text-xs text-muted-foreground mt-1">{sub}</p>}</CardContent>
    </Card>
  )
}

function ShopCell({ r }: { r: Any }) {
  return (
    <span>
      {r.shopPage ? <Link className="hover:text-primary underline-offset-2 hover:underline" href={r.shopPage}>{r.shopName}</Link> : r.shopName}
      {r.shopSite && <> · <a className="text-muted-foreground hover:text-primary" href={r.shopSite} target="_blank" rel="noopener noreferrer">site</a></>}
    </span>
  )
}


const regionNames = typeof Intl !== 'undefined' && 'DisplayNames' in Intl
  ? new Intl.DisplayNames(['en'], { type: 'region' })
  : null

function countryInfo(raw: unknown): { name: string; flagUrl?: string } {
  const code = String(raw ?? '').trim()
  if (!code || code === '??' || /^unknown$/i.test(code)) return { name: 'Unknown' }
  const mapped = findCountryMapping(code)
  if (mapped) return { name: mapped.name, flagUrl: mapped.flagUrl }
  if (/^[A-Za-z]{2}$/.test(code) && regionNames) {
    try {
      const name = regionNames.of(code.toUpperCase())
      if (name && name.toUpperCase() !== code.toUpperCase() && !/^unknown/i.test(name)) {
        return { name, flagUrl: 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1/' + code.toLowerCase() + '.svg' }
      }
    } catch { /* keep the raw code */ }
  }
  return { name: code }
}

function CountryName({ code }: { code: unknown }) {
  const { name, flagUrl } = countryInfo(code)
  return (
    <span className="inline-flex items-start gap-1.5 min-w-0 max-w-full">
      {flagUrl ? <img src={flagUrl} alt="" className="mt-0.5 h-3.5 w-3.5 shrink-0 rounded-[2px] object-cover" /> : null}
      <span className="whitespace-normal break-words">{name}</span>
    </span>
  )
}

const FLAG_LABEL: Record<string, string> = { stale: 'Not refreshed 48 h+', drop: 'Product count dropped', errors: 'Crawl errors', zero: 'Returned 0 products', empty: 'No products found', undated: 'Old crawler data', noprice: 'Few prices', noimage: 'Few photos', partial: 'Catalog may be incomplete' }
const pct = (v: any) => (v == null ? '–' : `${Math.round(Number(v) * 100)}%`)

function Freshness({ f }: { f: Any }) {
  const b = f.buckets || {}
  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">Shop freshness</CardTitle>
        <CardDescription>
          {n(f.shopsWithProducts)} shops with products ({n(f.products)} products), as of {when(f.generatedAt)}. Checked after every hourly and daily refresh.
          {' '}{pct(f.pricedShare)} of products have a price and {pct(f.stockShare)} show stock (only when the shop states it).
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <div className="grid grid-cols-2 md:grid-cols-4 gap-4 text-sm">
          <div><div className="text-muted-foreground">Up to date (within 24 h)</div><div className="text-xl font-semibold text-green-600">{n(b.fresh)}</div></div>
          <div><div className="text-muted-foreground">24–48 h old</div><div className="text-xl font-semibold text-amber-600">{n(b.aging)}</div></div>
          <div><div className="text-muted-foreground">Stale (over 48 h)</div><div className={`text-xl font-semibold ${b.stale ? 'text-red-600' : ''}`}>{n(b.stale)}</div></div>
          <div><div className="text-muted-foreground">Flagged</div><div className={`text-xl font-semibold ${f.flagged ? 'text-red-600' : ''}`}>{n(f.flagged)}</div></div>
        </div>
        <Table rows={f.flaggedShops} empty="No shops flagged. Every shop with products refreshed normally." cols={[
          { key: 'name', label: 'Shop', render: r => <ShopCell r={{ shopName: r.name, shopPage: r.shopPage, shopSite: r.shopSite }} /> },
          { key: 'reasons', label: 'Reason', render: r => (r.flags || []).map((fl: string, i: number) => <div key={i}><span className="font-medium">{FLAG_LABEL[fl] || fl}</span>{r.reasons?.[i] ? `: ${r.reasons[i]}` : ''}</div>) },
          { key: 'fetchedAt', label: 'Last refresh', render: r => <span className="whitespace-nowrap">{when(r.fetchedAt)}</span> },
          { key: 'products', label: 'Products', right: true },
        ]} />
      </CardContent>
    </Card>
  )
}


function ShopsAdded({ a }: { a: Any }) {
  return (
    <Card>
      <CardHeader>
        <CardTitle className="text-base">Shops added</CardTitle>
        <CardDescription>
          How many shops went live on bitcoinlistings.org in each period, counted from each shop&apos;s added date. Rolling windows from now, as of {when(a.computedAt)}.
          {a.undated ? ` ${n(a.undated)} live shop${a.undated === 1 ? '' : 's'} ha${a.undated === 1 ? 's' : 've'} no added date and ${a.undated === 1 ? 'is' : 'are'} not in the period counts.` : ''}
        </CardDescription>
      </CardHeader>
      <CardContent>
        <div className="grid grid-cols-2 md:grid-cols-5 gap-4 text-sm">
          <div><div className="text-muted-foreground">Last 24 hours</div><div className="text-xl font-semibold tabular-nums">{n(a.hours24)}</div></div>
          <div><div className="text-muted-foreground">Last 7 days</div><div className="text-xl font-semibold tabular-nums">{n(a.days7)}</div></div>
          <div><div className="text-muted-foreground">Last 30 days</div><div className="text-xl font-semibold tabular-nums">{n(a.days30)}</div></div>
          <div><div className="text-muted-foreground">Last 365 days</div><div className="text-xl font-semibold tabular-nums">{n(a.days365)}</div></div>
          <div><div className="text-muted-foreground">All time</div><div className="text-xl font-semibold tabular-nums">{n(a.allTime)}</div></div>
        </div>
      </CardContent>
    </Card>
  )
}

export default function AdminStatsPage() {
  const { data: session, status } = useSession()
  const [days, setDays] = useState(30)
  const [data, setData] = useState<Any | null>(null)
  const [loading, setLoading] = useState(false)
  const [error, setError] = useState('')
  const isAdmin = (session?.user as any)?.role === 'admin'

  const load = async () => {
    setLoading(true); setError('')
    try {
      const r = await fetch(`/api/admin/stats?days=${days}`, { cache: 'no-store' })
      const d = await r.json()
      if (!r.ok) throw new Error(d.error || `HTTP ${r.status}`)
      setData(d)
      if (d.ok === false) setError(d.error)
    } catch (e) {
      setError((e as Error).message)
    } finally { setLoading(false) }
  }
  useEffect(() => { if (isAdmin) load() /* eslint-disable-next-line react-hooks/exhaustive-deps */ }, [isAdmin, days])

  if (status === 'loading') return <div className="min-h-screen grid place-items-center"><Loader2 className="h-6 w-6 animate-spin" /></div>
  if (!session) return (
    <div className="min-h-screen bg-background"><Header /><main className="py-16 px-4 text-center"><p className="mb-4">Sign in as an admin to see site stats.</p><Button onClick={() => signIn()}>Sign in</Button></main></div>
  )
  if (!isAdmin) return (
    <div className="min-h-screen bg-background"><Header /><main className="py-16 px-4 text-center"><p>Admin access required.</p></main></div>
  )

  const t = data?.totals
  const s = data?.site
  return (
    <div className="min-h-screen bg-background">
      <Header />
      <main className="py-10 px-4">
        <div className="container mx-auto max-w-6xl space-y-6">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <Link href="/admin" className="inline-flex items-center gap-1 text-sm text-muted-foreground hover:text-foreground"><ArrowLeft className="h-4 w-4" /> Admin Dashboard</Link>
              <h1 className="text-3xl font-bold mt-1">Site stats</h1>
              <p className="text-sm text-muted-foreground">
                Own tracking, no cookies, bots skipped. Counting since {when(data?.trackingSince)}. Times are Stockholm time.
                {data && data.tracking === false && ' Tracking is switched off (data/stats_config.json).'}
              </p>
            </div>
            <div className="flex items-center gap-2">
              {[1, 7, 30, 90].map(d => (
                <Button key={d} size="sm" variant={days === d ? 'default' : 'outline'} onClick={() => setDays(d)}>{d === 1 ? 'Today' : `${d} days`}</Button>
              ))}
              <Button size="sm" variant="ghost" onClick={load} disabled={loading} aria-label="Reload">{loading ? <Loader2 className="h-4 w-4 animate-spin" /> : <RefreshCw className="h-4 w-4" />}</Button>
            </div>
          </div>

          {error && <p className="text-sm text-red-600">{error}</p>}

          {t && (
            <div className="grid grid-cols-2 md:grid-cols-4 gap-4">
              <Stat label="Page views today" value={n(t.today.views)} sub={`${n(t.today.visitors)} visitors`} />
              <Stat label="Page views, 7 days" value={n(t.d7.views)} sub={`${n(t.d7.visitors)} visitor-days`} />
              <Stat label="Page views, 30 days" value={n(t.d30.views)} sub={`${n(t.d30.visitors)} visitor-days`} />
              <Stat label="Shop clicks, 30 days" value={n(t.d30.clicks)} sub={`${n(t.d30.searches)} searches`} />
            </div>
          )}
          <p className="text-xs text-muted-foreground -mt-3">Visitors are counted once per day (the anonymous id changes daily), so multi-day totals are visitor-days.</p>

          {data?.daily && (
            <Card>
              <CardHeader><CardTitle className="text-base">Daily traffic (last 30 days)</CardTitle></CardHeader>
              <CardContent className="h-72">
                {data.daily.length ? (
                  <ResponsiveContainer width="100%" height="100%">
                    <BarChart data={data.daily}>
                      <CartesianGrid strokeDasharray="3 3" opacity={0.3} />
                      <XAxis dataKey="day" tickFormatter={(d: string) => fmtDay(d)} fontSize={12} minTickGap={24} interval="preserveStartEnd" />
                      <YAxis allowDecimals={false} fontSize={12} />
                      <Tooltip labelFormatter={(d: any) => fmtDay(String(d))} />
                      <Legend />
                      <Bar dataKey="views" name="Page views" fill="#F7931A" />
                      <Bar dataKey="visitors" name="Visitors" fill="#0078FF" />
                      <Bar dataKey="clicks" name="Shop clicks" fill="#16a34a" />
                    </BarChart>
                  </ResponsiveContainer>
                ) : <p className="text-sm text-muted-foreground">No visits recorded yet.</p>}
              </CardContent>
            </Card>
          )}

          {data?.ok && (
            <div className="grid md:grid-cols-2 gap-6">
              <Card><CardHeader><CardTitle className="text-base">Top pages</CardTitle></CardHeader><CardContent>
                <Table rows={data.topPages} cols={[{ key: 'path', label: 'Page', render: r => <a className="hover:text-primary" href={r.path} target="_blank" rel="noopener noreferrer">{r.path}</a> }, { key: 'views', label: 'Views', right: true }, { key: 'visitors', label: 'Visitors', right: true }]} />
              </CardContent></Card>
              <div className="space-y-6">
                <Card><CardHeader><CardTitle className="text-base">Referrers</CardTitle></CardHeader><CardContent>
                  <Table rows={data.referrers} empty="No outside referrers yet." cols={[{ key: 'ref', label: 'Site' }, { key: 'views', label: 'Views', right: true }]} />
                </CardContent></Card>
                <Card><CardHeader><CardTitle className="text-base">Countries</CardTitle></CardHeader><CardContent>
                  <Table rows={data.countries} cols={[{ key: 'country', label: 'Country', wrap: true, render: r => <CountryName code={r.country} /> }, { key: 'views', label: 'Views', right: true }, { key: 'visitors', label: 'Visitors', right: true }]} />
                </CardContent></Card>
              </div>
              <Card><CardHeader><CardTitle className="text-base">Top searches</CardTitle></CardHeader><CardContent>
                <Table rows={data.topSearches} cols={[{ key: 'q', label: 'Search', render: r => <a className="hover:text-primary" href={`/search?q=${encodeURIComponent(r.q)}`} target="_blank" rel="noopener noreferrer">{r.q}</a> }, { key: 'count', label: 'Times', right: true }, { key: 'results', label: 'Results', right: true }]} />
              </CardContent></Card>
              <Card><CardHeader><CardTitle className="text-base">Searches with zero results</CardTitle><CardDescription>Ideas for new shops to find.</CardDescription></CardHeader><CardContent>
                <Table rows={data.zeroResultSearches} empty="None yet." cols={[{ key: 'q', label: 'Search' }, { key: 'count', label: 'Times', right: true }, { key: 'last', label: 'Last', render: r => when(r.last) }]} />
              </CardContent></Card>
              <Card><CardHeader><CardTitle className="text-base">Outbound clicks by shop</CardTitle></CardHeader><CardContent>
                <Table rows={data.clicksByShop} cols={[{ key: 'shop', label: 'Shop', render: r => <ShopCell r={r} /> }, { key: 'clicks', label: 'Clicks', right: true }, { key: 'affiliate', label: 'Affiliate', right: true }, { key: 'visitors', label: 'Visitors', right: true }]} />
              </CardContent></Card>
              <Card><CardHeader><CardTitle className="text-base">Outbound clicks by product</CardTitle></CardHeader><CardContent>
                <Table rows={data.clicksByProduct} cols={[{ key: 'product', label: 'Product', render: r => <a className="hover:text-primary" href={r.url} target="_blank" rel="noopener noreferrer">{r.product}</a> }, { key: 'shop', label: 'Shop', render: r => <ShopCell r={r} /> }, { key: 'clicks', label: 'Clicks', right: true }, { key: 'affiliate', label: 'Aff.', render: r => (r.affiliate ? 'yes' : '') }]} />
              </CardContent></Card>
            </div>
          )}

          {data?.freshness && <Freshness f={data.freshness} />}

          {data?.shopsAdded && <ShopsAdded a={data.shopsAdded} />}

          {s && (
            <Card>
              <CardHeader><CardTitle className="text-base">Site data</CardTitle></CardHeader>
              <CardContent className="grid grid-cols-2 md:grid-cols-4 gap-4 text-sm">
                <div><div className="text-muted-foreground">Shops live</div><div className="text-xl font-semibold">{n(s.shopsLive)}</div><div className="text-xs text-muted-foreground">{n(s.shopsLightning)} Lightning · {n(s.shopsOnchain)} on-chain</div></div>
                <div><div className="text-muted-foreground">Products</div><div className="text-xl font-semibold">{n(s.products)}</div></div>
                <div><div className="text-muted-foreground">Gift cards</div><div className="text-xl font-semibold">{n(s.giftCards)}</div><div className="text-xs text-muted-foreground">{n(s.giftBrands)} brands</div></div>
                <div><div className="text-muted-foreground">Last refresh</div><div className="text-xs">Index built {when(s.indexBuiltAt)}</div><div className="text-xs">Gift cards {when(s.giftUpdatedAt)}</div><div className="text-xs">Deployed {when(s.builtAt)}</div>{s.deploymentId && <div className="text-[10px] text-muted-foreground truncate max-w-[9rem]" title={s.deploymentId}>{s.deploymentId}</div>}</div>
              </CardContent>
            </Card>
          )}
        </div>
      </main>
    </div>
  )
}
