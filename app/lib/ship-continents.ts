/** Geographic groupings for the shop-page Ships-to card. Codes follow ISO 3166-1 alpha-2
 *  (plus XK). Assignments are continental, not political: Cyprus is listed with Europe
 *  because it is in the EU shipping area; Russia with Europe; Turkey and the Caucasus
 *  with Asia; Greenland with the Americas. Uninhabited/Antarctic territories go in Other. */

export const CONTINENT_LABEL = {
  europe: 'Europe',
  asia: 'Asia',
  americas: 'Americas',
  africa: 'Africa',
  oceania: 'Oceania',
  other: 'Other',
} as const

export type ContinentId = keyof typeof CONTINENT_LABEL

export const CONTINENT_ORDER: ContinentId[] = ['europe', 'asia', 'americas', 'africa', 'oceania', 'other']

const GROUPS: Record<ContinentId, string[]> = {
  europe: 'AD AL AT AX BA BE BG BY CH CY CZ DE DK EE ES FI FO FR GB GG GI GR HR HU IE IM IS IT JE LI LT LU LV MC MD ME MK MT NL NO PL PT RO RS RU SE SI SK SM SJ UA VA XK'.split(' '),
  asia: 'AE AF AM AZ BD BH BN BT CN GE HK ID IL IN IQ IR JO JP KG KH KP KR KW KZ LA LB LK MM MN MO MV MY NP OM PH PK PS QA SA SG SY TH TJ TL TM TR TW UZ VN YE IO'.split(' '),
  americas: 'AG AI AR AW BB BM BO BQ BR BS BZ CA CL CO CR CU CW DM DO EC FK GD GF GL GP GT GY HN HT JM KN KY LC MF MQ MS MX NI PA PE PM PR PY SR SV SX TC TT US UY VC VE VG VI BL'.split(' '),
  africa: 'AO BF BI BJ BW CD CF CG CI CM CV DJ DZ EG EH ER ET GA GH GM GN GQ GW KE KM LR LS LY MA MG ML MR MU MW MZ NA NE NG RE RW SC SD SL SN SO SS ST SZ TD TG TN TZ UG YT ZA ZM ZW SH'.split(' '),
  oceania: 'AS AU CK CX CC FJ FM GU KI MH MP NC NF NR NU NZ PF PG PN PW SB TK TO TV VU WF WS UM'.split(' '),
  other: 'AQ BV HM TF GS'.split(' '),
}

const CONTINENT_OF: Record<string, ContinentId> = {}
for (const id of CONTINENT_ORDER) {
  for (const code of GROUPS[id]) CONTINENT_OF[code] = id
}

export function continentOf(code: string): ContinentId {
  return CONTINENT_OF[code.toUpperCase()] || 'other'
}

export function groupByContinent(codes: string[]): { id: ContinentId; label: string; codes: string[] }[] {
  const buckets: Record<ContinentId, string[]> = {
    europe: [], asia: [], americas: [], africa: [], oceania: [], other: [],
  }
  for (const code of codes) buckets[continentOf(code)].push(code)
  return CONTINENT_ORDER
    .filter(id => buckets[id].length > 0)
    .map(id => ({ id, label: CONTINENT_LABEL[id], codes: buckets[id] }))
}

/** High-traffic markets, shown first when present in a shop's list. GB is the UK. */
export const MAJOR_MARKETS = [
  'US', 'GB', 'DE', 'CA', 'AU', 'SE', 'FR', 'NL', 'IT', 'ES', 'JP',
  'NO', 'DK', 'FI', 'CH', 'NZ', 'IE', 'AT', 'BE', 'PL', 'BR', 'MX',
] as const

export const FLAG_ICON_BASE = 'https://cdn.jsdelivr.net/npm/flag-icons@7.5.0/flags/1x1'

export function flagUrl(code: string): string {
  return `${FLAG_ICON_BASE}/${code.toLowerCase()}.svg`
}
