'use client'

import { useMemo, useState } from 'react'
import Link from 'next/link'
import { useI18n } from '@/components/i18n-provider'
import { RegionArt, squareFlagUrl } from '@/components/esim-region-art'

export type EsimTile = {
  slug: string
  kind: 'country' | 'region' | 'other'
  name: string
  n: number
  flag: string
}

const TILE =
  'group flex h-full min-w-0 flex-col overflow-hidden rounded-2xl border border-border bg-card shadow-sm transition hover:border-primary/40 hover:shadow-md'
const GRID =
  'grid grid-cols-2 gap-2 min-[390px]:gap-3 sm:gap-4 md:grid-cols-3 lg:grid-cols-4'

function Tile({ t }: { t: EsimTile }) {
  return (
    <Link href={'/esim/' + t.slug} className={TILE}>
      <span className="relative block aspect-square w-full bg-muted">
        {t.kind === 'country' ? (
          // eslint-disable-next-line @next/next/no-img-element
          <img
            src={squareFlagUrl(t.flag)}
            alt=""
            width={600}
            height={600}
            loading="lazy"
            decoding="async"
            className="absolute inset-0 h-full w-full object-cover"
          />
        ) : (
          <RegionArt slug={t.slug} />
        )}
      </span>
      <span className="flex flex-1 flex-col gap-0.5 p-3">
        <span className="text-sm font-medium leading-snug group-hover:text-primary">{t.name}</span>
        <span className="text-xs tabular-nums text-muted-foreground">{t.n.toLocaleString()}</span>
      </span>
    </Link>
  )
}

function Grid({ tiles }: { tiles: EsimTile[] }) {
  if (!tiles.length) return null
  return (
    <ul className={GRID}>
      {tiles.map(t => (
        <li key={t.slug} className="min-w-0">
          <Tile t={t} />
        </li>
      ))}
    </ul>
  )
}

function Section({ title, tiles }: { title: string; tiles: EsimTile[] }) {
  if (!tiles.length) return null
  return (
    <section>
      <h2 className="mb-3 text-sm font-semibold tracking-tight text-foreground">{title}</h2>
      <Grid tiles={tiles} />
    </section>
  )
}

export function EsimCountryGrid({
  regions,
  popular,
  countries,
  other,
}: {
  regions: EsimTile[]
  popular: EsimTile[]
  countries: EsimTile[]
  other: EsimTile[]
}) {
  const { t } = useI18n()
  const [q, setQ] = useState('')
  const needle = q.trim().toLocaleLowerCase()
  const match = (tile: EsimTile) =>
    !needle ||
    tile.name.toLocaleLowerCase().includes(needle) ||
    tile.slug.includes(needle.replace(/\s+/g, '-'))

  const p = useMemo(() => popular.filter(match), [popular, needle])
  const r = useMemo(() => regions.filter(match), [regions, needle])
  const c = useMemo(() => countries.filter(match), [countries, needle])
  const o = useMemo(() => other.filter(match), [other, needle])

  const searching = !!needle
  const found = useMemo(() => {
    if (!searching) return []
    const seen = new Set<string>()
    const out: EsimTile[] = []
    for (const tile of [...p, ...r, ...c, ...o]) {
      if (seen.has(tile.slug)) continue
      seen.add(tile.slug)
      out.push(tile)
    }
    return out
  }, [searching, p, r, c, o])

  return (
    <div>
      <form
        className="mt-6 max-w-3xl min-w-0"
        onSubmit={e => e.preventDefault()}
      >
        <label className="block">
          <span className="sr-only">{t('searchEsims')}</span>
          <input
            type="search"
            value={q}
            onChange={e => setQ(e.target.value)}
            placeholder={t('searchEsims')}
            className="h-12 w-full rounded-full border border-border bg-card px-5 text-base shadow-sm outline-none focus:border-primary/50 focus:ring-2 focus:ring-primary/20"
          />
        </label>
      </form>
      <div className="mt-8 space-y-10">
        {searching ? (
          found.length ? <Grid tiles={found} /> : <p className="text-muted-foreground">{t('noEsims', { q })}</p>
        ) : (
          <>
            <Section title={t('esimPopular')} tiles={p} />
            <Section title={t('esimRegional')} tiles={r} />
            <Section title={t('esimCountries')} tiles={c} />
            {o.length > 0 && (
              <p className="text-sm text-muted-foreground">
                <Link href={'/esim/' + o[0].slug} className="hover:text-foreground">
                  {t('esimOther')}
                  <span className="tabular-nums"> · {o[0].n.toLocaleString()}</span>
                </Link>
              </p>
            )}
          </>
        )}
      </div>
    </div>
  )
}
