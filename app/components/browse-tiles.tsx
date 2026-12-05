import Link from 'next/link'
import { getLocale } from '@/lib/i18n/get-locale'
import { catLabel } from '@/lib/i18n/browse-labels'
import { tileSrcs, type BrowseNode } from '@/lib/browse'

const fmt = (n: number) => n.toLocaleString('en-US')

/** Category tiles with a representative product photo; plain text tile when no photo. */
export function BrowseTiles({ nodes, imgs, hrefOf, size = 'md' }: { nodes: BrowseNode[]; imgs: Map<number, string>; hrefOf: (k: string) => string; size?: 'md' | 'lg' }) {
  if (!nodes.length) return null
  const cols = size === 'lg' ? 'grid-cols-2 sm:grid-cols-3 lg:grid-cols-5' : 'grid-cols-2 sm:grid-cols-3 lg:grid-cols-4'
  return (
    <div className={`grid ${cols} gap-3`}>
      {nodes.map(n => {
        const srcs = tileSrcs(n, imgs), img = srcs[0], fb = srcs.slice(1).join('|') || undefined
        return (
          <Link key={n.k} href={hrefOf(n.k)} className="group flex flex-col overflow-hidden rounded-xl border bg-card hover:border-foreground/40 hover:shadow-sm transition">
            {img ? (
              <div className="relative aspect-[4/3] overflow-hidden bg-white">
                {/* eslint-disable-next-line @next/next/no-img-element */}
                <img src={img} data-fb={fb} alt="" loading="lazy" className="absolute inset-0 h-full w-full object-contain p-3 transition-transform group-hover:scale-[1.03]" />
              </div>
            ) : (
              <div className="flex aspect-[4/3] items-center justify-center bg-muted/40">
                <span className="text-4xl font-bold text-muted-foreground/60">{n.l.slice(0, 1)}</span>
              </div>
            )}
            <div className="flex items-baseline justify-between gap-2 px-3 py-2.5">
              <span className="font-semibold leading-tight">{catLabel(getLocale(), n.k, n.l)}</span>
              <span className="shrink-0 text-xs tabular-nums text-muted-foreground">{fmt(n.n)}</span>
            </div>
          </Link>
        )
      })}
    </div>
  )
}

/** Horizontal department strip (homepage mockup). */
export function BrowseStrip({ nodes, imgs, hrefOf }: { nodes: BrowseNode[]; imgs: Map<number, string>; hrefOf: (k: string) => string }) {
  return (
    <div className="-mx-4 flex snap-x gap-3 overflow-x-auto px-4 pb-2 xl:mx-0 xl:px-0">
      {nodes.map(n => {
        const srcs = tileSrcs(n, imgs), img = srcs[0], fb = srcs.slice(1).join('|') || undefined
        return (
          <Link key={n.k} href={hrefOf(n.k)} className="group w-32 shrink-0 snap-start overflow-hidden rounded-xl border bg-card hover:border-foreground/40 sm:w-36">
            <div className="relative flex aspect-square items-center justify-center overflow-hidden bg-white">
              {img
                // eslint-disable-next-line @next/next/no-img-element
                ? <img src={img} data-fb={fb} alt="" loading="lazy" className="absolute inset-0 h-full w-full object-contain p-2" />
                : <span className="text-2xl font-semibold text-muted-foreground">{n.l.slice(0, 1)}</span>}
            </div>
            <div className="px-2 py-2 text-center text-sm font-semibold leading-tight">{catLabel(getLocale(), n.k, n.l)}</div>
          </Link>
        )
      })}
    </div>
  )
}
