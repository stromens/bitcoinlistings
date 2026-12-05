/** Cross-language query expansion (zero AI at query time).
 *  Data: ./xlang-dict.json, a static, versioned dictionary built offline by tools/build_xlang.py from open data
 *  (Wiktionary translation tables + inflection forms via kaikki.org, wordfreq word frequencies for false-friend checks)
 *  plus tools/xlang_curated.json. Forms are stored already normalized exactly like engine tokens().
 *
 *  Each form carries flags computed at build time:
 *   Q (1) usable as a query word without a language hint (not a common word with another meaning in any language)
 *   V (2) safe to add as a variant for other-language queries (also grounded: it occurs in product titles)
 *   H (4) usable as a query word when the visitor's detected language is the form's language
 *  Ambiguous words ('vis' = fish in Dutch, screw in French) only expand when the detected language picks one meaning. */
import XL from './xlang-dict.json'

export const XL_PIVOT = 0.975   // the English equivalent of a foreign query word: exact match, ranked after native-language matches
export const XL_FORM = 0.92     // the same thing in a third language: below exact matches
export const XL_SYN = 0.5       // English synonyms of the pivot ('fish' -> seafood)

type Form = { l: string; t: string; f: number }
type Dict = { version: string; concepts: [string, string][] }
const D = XL as unknown as Dict

// key -> packed entries (concept << 9 | lang << 3 | flags); built once per instance, forms of a concept parsed on demand
const LANG_IDS: string[] = ['en']
const LANG_IX = new Map<string, number>([['en', 0]])
let BY_KEY: Map<string, number[]> | null = null
function load() {
  if (BY_KEY) return BY_KEY
  const m = new Map<string, number[]>()
  const add = (t: string, packed: number) => { const a = m.get(t); if (a) a.push(packed); else m.set(t, [packed]) }
  D.concepts.forEach(([en, enc], c) => {
    add(en, (c << 9) | 7)
    let p = 0
    while (p < enc.length) {
      const eq = enc.indexOf('=', p)
      const l = enc.slice(p, eq)
      let li = LANG_IX.get(l)
      if (li === undefined) { li = LANG_IDS.length; LANG_IDS.push(l); LANG_IX.set(l, li) }
      let semi = enc.indexOf(';', eq)
      if (semi < 0) semi = enc.length
      let q = eq + 1
      while (q < semi) {
        let comma = enc.indexOf(',', q)
        if (comma < 0 || comma > semi) comma = semi
        const tl = enc.lastIndexOf('~', comma)
        add(enc.slice(q, tl), (c << 9) | (li << 3) | (+enc.slice(tl + 1, comma)))
        q = comma + 1
      }
      p = semi + 1
    }
  })
  BY_KEY = m
  return m
}
const FORMS = new Map<number, Form[]>()
function formsOf(c: number): Form[] {
  let list = FORMS.get(c)
  if (list) return list
  const [en, enc] = D.concepts[c]
  list = [{ l: 'en', t: en, f: 7 }]
  for (const seg of enc.split(';')) {
    const eq = seg.indexOf('=')
    const l = seg.slice(0, eq)
    for (const tf of seg.slice(eq + 1).split(',')) {
      const i = tf.lastIndexOf('~')
      list.push({ l, t: tf.slice(0, i), f: +tf.slice(i + 1) })
    }
  }
  FORMS.set(c, list)
  return list
}
const unpack = (x: number) => ({ c: x >> 9, l: LANG_IDS[(x >> 3) & 63], f: x & 7 })

export const XLANG_VERSION = D.version
export function xlHas(t: string): boolean { return load().has(t) }

/** Which concept (and language) a query token means, or null when unknown / ambiguous. */
export function xlLookup(t: string, hint?: string): { c: number; l: string } | null {
  const raw = load().get(t)
  if (!raw) return null
  const ents = raw.map(unpack)
  const one = (xs: { c: number; l: string }[]) => {
    const cs = new Set(xs.map(x => x.c))
    return cs.size === 1 ? xs[0] : null
  }
  // English headwords win: most catalogues are English and an English word is never treated as foreign
  const en = ents.filter(e => e.l === 'en')
  if (hint && hint !== 'en') {
    const h = ents.filter(e => e.l === hint && (e.f & 4))
    if (h.length) return one(h)
  }
  if (en.length) return one(en)
  return one(ents.filter(e => e.f & 1))
}

/** English pivot word for a foreign query token (used for category words), or ''. */
export function xlPivot(t: string, hint?: string): string {
  const r = xlLookup(t, hint)
  return r && r.l !== 'en' ? D.concepts[r.c][0] : ''
}

/** Variants for a query token: same-language inflections 1, English pivot XL_PIVOT, other languages XL_FORM. */
export function xlVariants(t: string, hint?: string): { pivot: string; lang: string; variants: Map<string, number> } | null {
  const r = xlLookup(t, hint)
  if (!r) return null
  const v = new Map<string, number>()
  const set = (s: string, w: number) => { if (s && s !== t && (v.get(s) || 0) < w) v.set(s, w) }
  for (const x of formsOf(r.c)) {
    if (x.l === 'en') { if (r.l !== 'en') set(x.t, XL_PIVOT); continue }
    if (x.l === r.l) { if (x.f & 3) set(x.t, 1); continue }   // other inflections of the query word, unless ambiguous
    if (x.f & 2) set(x.t, XL_FORM)
  }
  return { pivot: r.l === 'en' ? '' : D.concepts[r.c][0], lang: r.l, variants: v }
}

export function xlStats() { const m = load(); let forms = 0; for (const a of m.values()) forms += a.length; return { version: D.version, concepts: D.concepts.length, forms, keys: m.size } }
