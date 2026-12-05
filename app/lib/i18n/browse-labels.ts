/** Localized browse category names, facet group labels and common facet values (colors, materials, gender, condition…).
 *  Generated from the English labels in public/ps/c, public/ps/f and public/ps/sf; unknown keys fall back to the English label. */
import DATA from '@/data/browse-labels.json'

type Loc = Record<string, string>
const D = DATA as { cat: Record<string, Loc>; facet: Record<string, Loc>; val: Record<string, Loc> }
const BY_EN: Record<string, Loc> = {}
for (const m of Object.values(D.facet)) if (m.en && !BY_EN[m.en]) BY_EN[m.en] = m
const loc = (l: string | null | undefined) => (!l || l === 'pcm' ? 'en' : l)

export function catLabel(locale: string | null | undefined, key: string, fallback: string): string {
  return D.cat[key]?.[loc(locale)] || fallback
}
export function facetLabel(locale: string | null | undefined, key: string, fallback: string): string {
  return D.facet[key]?.[loc(locale)] || fallback
}
export function facetValueLabel(locale: string | null | undefined, label: string): string {
  return D.val[label]?.[loc(locale)] || label
}

/** Translate an active-chip label of the form "Group: value" (falls back to the original text). */
export function facetChipLabel(locale: string | null | undefined, key: string | undefined, label: string): string {
  const i = label.indexOf(': ')
  if (i < 0) return facetValueLabel(locale, label)
  const group = label.slice(0, i), value = label.slice(i + 2)
  const g = (key && D.facet[key]?.[loc(locale)]) || BY_EN[group]?.[loc(locale)] || group
  return `${g}: ${facetValueLabel(locale, value)}`
}
