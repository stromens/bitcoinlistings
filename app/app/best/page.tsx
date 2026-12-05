import type { Metadata } from 'next'
import Link from 'next/link'
import { notFound } from 'next/navigation'
import { SiteShell } from '@/components/site-shell'
import { BetaPill } from '@/components/beta-pill'
import { fmtN } from '@/lib/seo'
import { fetchPriceRates } from '@/lib/price-rates'
import { prototypesAllowed, PROTOTYPE_ROBOTS } from '@/lib/prototypes-admin'
import { bestPages, bestItemsLive, satsLabel } from '@/lib/prototypes'

export const dynamic = 'force-dynamic'

export async function generateMetadata(): Promise<Metadata> {
  if (!(await prototypesAllowed())) return { title: 'Not found', robots: PROTOTYPE_ROBOTS }
  return { title: { absolute: 'Best products by price in sats' }, robots: PROTOTYPE_ROBOTS }
}

export default async function BestIndexPage() {
  if (!(await prototypesAllowed())) notFound()
  const rates = (await fetchPriceRates())?.rates || null
  const pages = bestPages().map(p => ({ p, n: bestItemsLive(p, rates).length })).filter(x => x.n > 0)
  return (
    <SiteShell>
      <div className="mx-auto max-w-6xl px-4 py-10">
        <div className="flex flex-wrap items-center gap-3">
          <h1 className="text-3xl sm:text-4xl font-bold tracking-tight">Best products by price in sats</h1>
          <BetaPill />
        </div>
        <ul className="mt-6 grid gap-3 sm:grid-cols-2">
          {pages.map(({ p, n }) => (
            <li key={p.slug}>
              <Link href={`/best/${p.slug}`} className="block rounded-xl border border-border bg-card px-4 py-3 hover:border-primary/40">
                <span className="font-semibold">{p.h1}</span>
                <span className="mt-1 block text-sm text-muted-foreground">{fmtN(n)} products · up to {satsLabel(p.maxSats)}</span>
              </Link>
            </li>
          ))}
        </ul>
      </div>
    </SiteShell>
  )
}
