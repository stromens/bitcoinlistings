import type { ReactNode } from 'react'
import type { SearchDoc } from '@/lib/search/engine'
import { flagUrl, groupByContinent } from '@/lib/ship-continents'
import { makeT } from '@/lib/i18n/t'
import type { MessageKey } from '@/lib/i18n/messages'

const SHIP_REGION_KEY: Record<string, MessageKey> = {
  EUROPE: 'esimEurope',
  NORDICS: 'shipRNordics',
  NA: 'regionNorthAmerica',
  GCC: 'shipRGulf',
  LATAM: 'esimLatinAmerica',
  SADC: 'shipRSouthernAfrica',
  INTL: 'shipRIntl',
}

const CONTINENT_KEY: Record<string, MessageKey> = {
  europe: 'esimEurope',
  asia: 'esimAsia',
  americas: 'shipCAmericas',
  africa: 'esimAfrica',
  oceania: 'esimOceania',
  other: 'esimOther',
}

const SMALL_LIST = 12

function countryName(code: string, dn: Intl.DisplayNames | null): string {
  try { return (dn && dn.of(code)) || code } catch { return code }
}

function TinyFlag({ code, name }: { code: string; name: string }) {
  return (
    <span className="inline-flex items-center gap-1 whitespace-nowrap">
      {/* eslint-disable-next-line @next/next/no-img-element */}
      <img src={flagUrl(code)} alt="" className="h-3 w-3 shrink-0 rounded-[1px] object-cover" />
      {name}
    </span>
  )
}

function FlagList({ codes, nameOf }: { codes: string[]; nameOf: (c: string) => string }) {
  return (
    <>
      {codes.map((c, i) => (
        <span key={c}>
          {i > 0 && <span aria-hidden="true"> · </span>}
          <TinyFlag code={c} name={nameOf(c)} />
        </span>
      ))}
    </>
  )
}

function Box({ children }: { children: ReactNode }) {
  return (
    <div className="mt-3 text-xs leading-relaxed text-muted-foreground" data-bl="ship-countries">
      {children}
    </div>
  )
}

/** Per-country shipping from the shop's own site (tools/ship_countries.py). */
export function ShipCountries({ ship, locale }: { ship?: SearchDoc['ship']; locale: string }) {
  if (!ship || !ship.l || ship.l === 'none') return null

  let dn: Intl.DisplayNames | null = null
  try { dn = new Intl.DisplayNames([locale, 'en'], { type: 'region' }) } catch { dn = null }
  const nameOf = (c: string) => countryName(c, dn)
  const sortCodes = (codes: string[]) =>
    [...codes].sort((a, b) => nameOf(a).localeCompare(nameOf(b), locale))

  const codes = sortCodes(ship.c || [])
  const excluded = sortCodes(ship.x || [])
  const t = makeT(locale)
  const regions = (ship.r || []).map(r => SHIP_REGION_KEY[r] ? t(SHIP_REGION_KEY[r]) : r)
  const contLabel = (g: { id: string; label: string }) => CONTINENT_KEY[g.id] ? t(CONTINENT_KEY[g.id]) : g.label
  const worldwide = !!ship.w && ship.l !== 'digital' && ship.l !== 'domestic'
  const digital = ship.l === 'digital'
  const domestic = ship.l === 'domestic'
  const continents = groupByContinent(codes)
  const shortList = codes.length > 0 && codes.length <= SMALL_LIST

  if (digital) {
    return <Box>{ship.s === 'digital-service' ? t('shipService') : t('shipDigital')}</Box>
  }

  const except = excluded.length > 0
    ? <>{t('shipExceptPrefix')} <FlagList codes={excluded} nameOf={nameOf} /></>
    : null

  if (shortList && !worldwide) {
    const prefix = (domestic ? t('shipsWithinPrefix') : t('uiShipsTo')) + ' '
    return (
      <Box>
        {prefix}
        <FlagList codes={codes} nameOf={nameOf} />
        {except && <> · {except}</>}
      </Box>
    )
  }

  const headline = worldwide
    ? t('shipsWorldwidePhrase')
    : codes.length > 0
      ? t('shipsToNCountries', { n: codes.length })
      : regions.length
        ? t('shipsToLine', { where: regions.join(', ') })
        : t('uiShipsTo')

  const regionCounts = !worldwide && continents.length > 1
    ? continents.map(g => `${contLabel(g)} ${g.codes.length}`).join(' · ')
    : ''

  if (codes.length === 0) {
    return (
      <Box>
        {headline}
        {except && <> · {except}</>}
      </Box>
    )
  }

  return (
    <Box>
      <details className="group">
        <summary className="cursor-pointer list-none marker:content-none hover:text-foreground [&::-webkit-details-marker]:hidden">
          {headline}
          {regionCounts && <> · {regionCounts}</>}
          {except && <> · {except}</>}
          {' '}
          <span className="underline decoration-muted-foreground/40 underline-offset-2">{t('shipShowAll')}</span>
        </summary>
        <div className="mt-2 space-y-2">
          {continents.map(g => (
            <div key={g.id}>
              <div className="text-[11px] text-muted-foreground/80">{contLabel(g)}</div>
              <div><FlagList codes={sortCodes(g.codes)} nameOf={nameOf} /></div>
            </div>
          ))}
        </div>
      </details>
    </Box>
  )
}
