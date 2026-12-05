/** Query side of the index-time multilingual + spec terms (zero AI). Mirrors tools/xterms.py.
 *  Index: a title word that is a foreign form of an allow-listed product noun also indexes '~<english>' (schroeven ->
 *  ~screw), compound heads too (houtschroeven -> schroeven + ~screw). Sizes index compact tokens (4,0 x 60mm -> 4x60mm
 *  4x60 4mm 60mm 6cm). Model codes index joined (WH-1000XM5 -> wh1000xm5). Data: ./xterms.json (tools/build_xterms.py). */
import XT from './xterms.json'

type Dict = { version: string; m: Record<string, string[]>; h?: string[]; c?: Record<string, string> }
const D = XT as unknown as Dict
let F2C: Map<string, string> | null = null
let COMP: Record<string, string> = {}
let CONC: Set<string> | null = null
function load() {
  if (F2C) return
  F2C = new Map(); CONC = new Set(); COMP = D.c || {}
  for (const [c, fs] of Object.entries(D.m)) { CONC.add(c); for (const w of c.split(' ')) CONC.add(w); for (const f of fs) F2C.set(f, c) }
}
export const XT_VERSION = D.version

function headOf(t: string): string { return Object.prototype.hasOwnProperty.call(COMP, t) ? COMP[t] : '' }

/** Extra query terms for one normalized query token: [term, weight]. The '~' terms only exist in the index for titles
 *  in other languages (and compounds), so they rank as translations (weight w, below native exact matches). */
export function xtVariants(t: string, w: number): [string, number][] {
  load()
  const out: [string, number][] = []
  // a multi-word concept from one foreign word ('olijfolie' = olive oil) needs the whole phrase, never one of its words
  const add = (c: string) => { out.push(['~' + c, w]); out.push([c, w]) }
  if (CONC!.has(t)) out.push(['~' + t, w])
  const c = F2C!.get(t)
  if (c) add(c)
  else {
    const h = headOf(t)
    if (h) { out.push([h, w]); add(F2C!.get(h)!) }
  }
  return out
}
/** the concept a title/query token stands for ('schroeven', 'houtdraadbout', 'screw' -> 'screw'); '' if none */
export function xtConcept(t: string): string {
  load()
  const c = F2C!.get(t); if (c) return c
  if (CONC!.has(t)) return t
  const h = headOf(t); return h ? (F2C!.get(h) || '') : ''
}
export function xtKnown(t: string): boolean { load(); return F2C!.has(t) || !!headOf(t) }

const UNIT: Record<string, string> = { mm: 'mm', cm: 'cm', m: 'm', meter: 'm', meters: 'm', metre: 'm', metres: 'm', ft: 'ft', foot: 'ft', feet: 'ft',
  in: 'in', inch: 'in', inches: 'in', zoll: 'in', '"': 'in', '\u201d': 'in', '\u2033': 'in',
  w: 'w', watt: 'w', watts: 'w', wp: 'w', kw: 'kw', v: 'v', volt: 'v', ah: 'ah', mah: 'mah', wh: 'wh', kwh: 'kwh', gb: 'gb', tb: 'tb', mb: 'mb',
  ml: 'ml', cl: 'cl', l: 'l', ltr: 'l', liter: 'l', litre: 'l', liters: 'l', litres: 'l', litro: 'l', litros: 'l',
  g: 'g', gr: 'g', gram: 'g', grams: 'g', gramm: 'g', gramos: 'g', grammi: 'g', kg: 'kg', kilo: 'kg', kilogram: 'kg', kilos: 'kg', oz: 'oz', lb: 'lb', lbs: 'lb' }
const UNITS_RE = Object.keys(UNIT).sort((a, b) => b.length - a.length).map(u => u.replace(/[.*+?^${}()|[\]\\"]/g, '\\$&')).join('|')
const NUM = '(\\d+(?:[.,]\\d+)?)'
const DIM = new RegExp(`(?<![\\w.,])${NUM}\\s*(${UNITS_RE})?\\s*[x\\u00d7*]\\s*${NUM}\\s*(${UNITS_RE})?(?![a-z0-9])`, 'g')
const ONE = new RegExp(`(?<![\\w.,])${NUM}\\s*-?\\s*(${UNITS_RE})(?![a-z0-9])(?!(?<=in)\\s*-?\\s*\\d)`, 'g')   // not '7 in 1'
function num(s: string, unit = ''): string {
  s = s.replace(',', '.')
  if ((unit === 'mah' || unit === 'g' || unit === 'ml') && /^\d{1,3}\.\d{3}$/.test(s)) s = s.replace('.', '')
  if (s.includes('.')) s = s.replace(/0+$/, '').replace(/\.$/, '')
  return s.replace('.', 'p')
}

/** '4,0 x 60 mm inox' -> '4x60mm inox', '100 W' -> '100w', '2.5 inch' -> '2p5in' (same tokens the index has) */
export function specQuery(q: string): string {
  if (!/\d/.test(q)) return q
  let t = q.toLowerCase()
  t = t.replace(DIM, (_m, a: string, u1: string | undefined, b: string, u2: string | undefined) => { const u = UNIT[u1 || u2 || ''] || ''; return ` ${num(a, u)}x${num(b, u)}${u} ` })
  t = t.replace(ONE, (_m, a: string, u0: string) => { const u = UNIT[u0]; return ` ${num(a, u)}${u} ` })
  return t.replace(/\s+/g, ' ').trim()
}

const NOJOIN = new Set(['x', 'size', 'maat', 'gr', 'nr', 'no', 'pack', 'set', 'pcs', 'stuk', 'st', 'per', 'for', 'and', 'with', 'met', 'mit', 'de', 'la', 'le', 'el', 'en', 'in', 'of', 'the', 'to', 'cm', 'mm', 'kg', 'ml', 'g', 'l', 'm', 'w', 'v'])
/** joinable model-code runs in query tokens: ['wh','1000xm5'] -> 'wh1000xm5' (callers keep it only if the index has it) */
export function modelJoins(toks: string[]): { i: number; n: number; j: string }[] {
  const out: { i: number; n: number; j: string }[] = []
  for (let i = 0; i + 1 < toks.length; i++) {
    const a = toks[i], b = toks[i + 1]
    if (NOJOIN.has(a) || NOJOIN.has(b) || !/^[a-z]{1,4}$/.test(a) || !/^\d[a-z0-9]{0,7}$/.test(b)) continue
    const c = toks[i + 2]
    if (c && /^\d+$/.test(b) && /^[a-z]{1,3}\d{0,2}$/.test(c) && !NOJOIN.has(c)) out.push({ i, n: 3, j: a + b + c })
    out.push({ i, n: 2, j: a + b })
  }
  return out
}
