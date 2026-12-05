// Ranked product search over bitcoinlistings businesses.
// Pure TypeScript, no DB needed: the index is built in memory from the listings + crawled "sells" data.
import { SYNONYM_GROUPS, BROADER, STOPWORDS, TRANSLATE } from './synonyms'
import { I18N_TERMS } from './i18n-terms'
import { hasAffiliate, AFFILIATE_RANK_MULT } from '@/lib/affiliates'
import { xlVariants, xlHas, xlPivot, XL_PIVOT, XL_FORM, XL_SYN } from './xlang'

export interface SearchDoc {
  id: string
  name: string
  website?: string | null
  category?: string | null
  description?: string | null
  lightningAccepted: boolean
  createdAt?: string
  country: { id: string; name: string; code: string; flagUrl: string } | null
  sells?: string        // short human summary of what the site sells (from its own pages)
  shipsTo?: string      // shop-stated shipping destinations, when known
  tags?: string[]       // curated keywords (product types, brands, models, synonyms)
  products?: string[]   // other site terms (headings, nav, weak concepts)
  cat?: string[]        // real product / collection titles from the shop's own catalog (Shopify, Woo, sitemap)
  catp?: string[]       // parallel: page path for each cat entry ('' = no known page); prefix-coded, see listings.ts
  base?: string         // shop origin the paths are relative to
  cati?: string[]       // parallel: product image URL suffix ('' = none); full URL = imgp + suffix
  imgp?: string         // per-shop common image URL prefix
  catc?: number[]       // per catalog item: taxonomy node index + 100 x source (0 title, 1 shop's own type/tags, 2 inferred from the shop); -1 none
  fav?: string          // the shop's favicon URL (its own site, or Google's s2 service as a fallback)
  cata?: number[]       // indices of catalog items detected as accessories (cases, protectors, chargers, hubs...)
  catn?: number         // the first catn catalog items are collections/categories; the rest are products
  catPrice?: string[]   // parallel: shop-stated price string ('' if unknown) — never invented
  catCur?: string[]     // parallel: ISO currency as the shop gave it
  catStock?: string[]   // parallel: 'in' | 'out' | 'preorder' | '' (empty = no shop signal)
  priceCheckedAt?: string  // ISO time the shop catalog (and its prices) was last crawled
  catalogSrc?: string      // shopify | woo | sitemap — how the catalog was read
  siteStatus?: string   // ok | dead | blocked | unknown
  adult?: number        // 1 = adult shop (set by the index build); kept out of default feeds, see lib/adult.ts
  ship?: ShipInfo       // per-country shipping evidence from the shop's own site (tools/ship_countries.py)
}

/** c = ISO countries, r = stated regions (EU, EUROPE, NA, INTL...), w = shop says worldwide, x = excluded countries,
 *  l = country | region | worldwide | domestic (store address only) | digital (no shipping; w = delivered online),
 *  s = checkout | woo-checkout | woo-rates | shopify-zones | policy-text | listing | shop-address | digital-digital | digital-service, u = evidence URL, at = date read. */
export interface ShipInfo { c?: string[]; r?: string[]; w?: 1; x?: string[]; l: string; s: string; u?: string; at?: string }

export interface SearchHit {
  doc: SearchDoc
  score: number
  matched: string[]     // tags / product names that matched (for highlighting)
  reasons: string[]     // plain-English why
  products: { title: string; path: string; img: string; price?: string; currency?: string; stock?: string }[]   // matching catalog items (path/img '' = unknown)
}

type FieldName = 'name' | 'tags' | 'sells' | 'catalog' | 'products' | 'description' | 'category'
const FIELD_WEIGHT: Record<FieldName, number> = { name: 3.2, tags: 4.0, sells: 2.6, catalog: 2.3, products: 1.4, description: 2.0, category: 1.2 }
const DEVICE_TERMS = new Set(['iphone', 'ipad', 'macbook', 'laptop', 'phone', 'smartphone', 'samsung', 'pixel', 'galaxy', 'tablet', 'computer', 'pc', 'notebook', 'mobile', 'cellphone', 'android'])
const ACCESSORY_TERMS = new Set(['case', 'cover', 'protector', 'charger', 'cable', 'holder', 'mount', 'skin', 'strap', 'sleeve', 'stand', 'pouch', 'grip', 'adapter', 'dock', 'hub', 'accessory', 'accessorie', 'pad', 'bag', 'repair', 'part'])
const QUERY_ACC_RE = /\b(case|cover|protector|screen ?guard|glass|film|charger|charging|cable|adapter|adaptor|hub|dock|sleeve|strap|band|holder|mount|stand|skin|pouch|stylus|pencil|keyboard|power ?bank|magsafe|accessor\w*|capa|funda|coque|housse|h[uü]lle|belkin|spigen|otterbox|esr|zagg|mophie|anker|ugreen|kensington|pitaka|casetify|case-?mate|pelican|incipio|nillkin|baseus|satechi|nomad|torras|uag|lifeproof|supcase|ringke|tech21|dbrand|logitech)\b/i
const MERCH_TERMS = new Set(['shirt', 't-shirt', 'tshirt', 'tee', 'hoodie', 'sweatshirt', 'mug', 'cup', 'sticker', 'cap', 'hat', 'beanie', 'poster', 'magazine', 'sock', 'tote', 'keychain', 'pin', 'patch', 'apron'])
const DEVICE_SELLER_TAGS = new Set(['smartphones', 'laptops', 'tablets', 'MacBook / Apple', 'computers & PC parts', 'electronics', 'de-Googled / privacy phones', 'Samsung Galaxy', 'Google Pixel'])
const ACCESSORY_SELLER_TAGS = new Set(['phone accessories', 'phone case', 'iphone case', 'phone cases'])
const FIELD_LABEL: Record<FieldName, string> = { name: 'name', tags: 'sells', sells: 'sells', catalog: 'products', products: 'site', description: 'description', category: 'category' }

export function normalize(s: string): string {
  let t = (s || '').normalize('NFC')
  // Arabic/Urdu: drop tatweel and harakat so the same word matches with or without marks
  t = t.replace(/[\u0640\u064B-\u065F\u0670\u06D6-\u06ED]/g, '')
  t = t.replace(/[إأآٱ]/g, 'ا').replace(/ى/g, 'ي').replace(/ؤ/g, 'و').replace(/ئ/g, 'ي')
  t = t.toLowerCase()
  // Fold Latin diacritics only (café, São, Kraków) without stripping marks in other scripts
  t = t.replace(/[A-Za-z\u00C0-\u024F\u1E00-\u1EFF]+/g, (word) =>
    word.normalize('NFKD').replace(/[\u0300-\u036f]/g, '')
  )
  t = t.replace(/[’'`´]/g, '')
  t = t.replace(/&/g, ' and ')
  // Keep letters, numbers, and combining marks (Indic matras, etc.). Split on punctuation only.
  t = t.replace(/[^\p{L}\p{N}\p{M}]+/gu, ' ').trim()
  // '3-D', '3 D', 'three d' -> '3d' (same for 2d/4d) so dimension words are one token on both sides
  t = t.replace(/(^| )(2|3|4|two|three|four) d(?= |$)/g, (_m, pre: string, n: string) => pre + (({ two: '2', three: '3', four: '4' } as Record<string, string>)[n] ?? n) + 'd')
  t = t.replace(/(^| )(2|4|5|8) k(?= |$)/g, '$1$2k')   // '4 K' -> '4k'
  return t
}

export function stem(w: string): string {
  // English plural folding only — do not stem CJK, Arabic, Devanagari, Cyrillic, etc.
  if (!/^[a-z0-9]+$/.test(w)) return w
  if (w.length <= 3 || /^\d/.test(w)) return w
  if (w.endsWith('ies') && w.length > 4) return w.slice(0, -3) + 'y'
  if (/(ss|us|is|os)$/.test(w)) return w
  if (/(xes|ches|shes|sses|zes)$/.test(w)) return w.slice(0, -2)
  if (w.endsWith('s') && !w.endsWith('ss')) return w.slice(0, -1)
  return w
}

export function tokens(s: string): string[] {
  return normalize(s).split(' ').filter(Boolean).map(stem)
}

function grams(toks: string[]): string[] {
  const out = [...toks]
  for (let i = 0; i + 1 < toks.length; i++) out.push(toks[i] + ' ' + toks[i + 1])
  return out
}

function editDistance(a: string, b: string, max: number): number {
  if (Math.abs(a.length - b.length) > max) return max + 1
  const prev = new Array(b.length + 1), cur = new Array(b.length + 1), prev2 = new Array(b.length + 1)
  for (let j = 0; j <= b.length; j++) prev[j] = j
  for (let i = 1; i <= a.length; i++) {
    cur[0] = i; let rowMin = cur[0]
    for (let j = 1; j <= b.length; j++) {
      const c = a[i - 1] === b[j - 1] ? 0 : 1
      cur[j] = Math.min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + c)
      if (i > 1 && j > 1 && a[i - 1] === b[j - 2] && a[i - 2] === b[j - 1]) cur[j] = Math.min(cur[j], prev2[j - 2] + 1)
      rowMin = Math.min(rowMin, cur[j])
    }
    if (rowMin > max) return max + 1
    for (let j = 0; j <= b.length; j++) { prev2[j] = prev[j]; prev[j] = cur[j] }
  }
  return prev[b.length]
}

interface Posting { tf: Partial<Record<FieldName, number>> }

export interface ProductHit { title: string; path: string; img: string; doc: SearchDoc; score: number; node?: number; price?: string; currency?: string; stock?: string }

/** Broad queries ("food"): mix shops AND sub-categories in the first rows (steak, coffee, honey, chocolate... not 40 coffees).
 *  Greedy: effective score = score x 0.55^(items already shown from that shop) x 0.65^(items already shown from that sub-category). */
function diversifyBroad(sorted: ProductHit[]): ProductHit[] {
  const out: ProductHit[] = [], shopN = new Map<string, number>(), subN = new Map<number, number>()
  // only items reasonably close to the best take part in the mixing; weak ones (a meat grinder for "meat") stay below
  const floor = (sorted[0]?.score || 0) * 0.4
  const rest = sorted.filter(p => p.score >= floor), weak = sorted.filter(p => p.score < floor)
  while (rest.length && out.length < 120) {
    let bi = 0, bs = -1
    for (let k = 0; k < Math.min(rest.length, 800); k++) {
      const p = rest[k]
      const e = p.score * Math.pow(0.55, shopN.get(p.doc.id) || 0) * Math.pow(0.65, subN.get(p.node ?? -1) || 0)
      if (e > bs) { bs = e; bi = k }
    }
    const p = rest.splice(bi, 1)[0]; out.push(p)
    shopN.set(p.doc.id, (shopN.get(p.doc.id) || 0) + 1); subN.set(p.node ?? -1, (subN.get(p.node ?? -1) || 0) + 1)
  }
  return out.concat(diversify(rest), diversify(weak))
}

/** Broad browsing with a lead list ("food"): rotate across sub-category groups so every group gets a slot early
 *  (meat, coffee, chocolate, honey, snacks...). Round 1 uses the lead slot counts (meat 3 for "food"), later rounds one
 *  slot per group. Inside a group the best item goes first, with a shop penalty so one shop doesn't take a whole group. */
function rotateGroups(sorted: ProductHit[], groupOf: (p: ProductHit) => string, lead: [string, number][]): ProductHit[] {
  const floor = (sorted[0]?.score || 0) * 0.3
  const byG = new Map<string, ProductHit[]>()
  const weak: ProductHit[] = [], other: ProductHit[] = []
  for (const p of sorted) {
    if (p.score < floor) { weak.push(p); continue }
    const g = groupOf(p)
    if (!lead.some(x => x[0] === g)) { other.push(p); continue }   // out-of-category title matches wait below
    if (!byG.has(g)) byG.set(g, []); byG.get(g)!.push(p)
  }
  // lead groups first in their order, then the others by their best item
  const order = lead.map(x => x[0]).filter(g => byG.has(g))
  const groups = order
  const first = new Map(lead)
  const out: ProductHit[] = [], shopN = new Map<string, number>()
  const take = (g: string, pen: number) => {
    const L = byG.get(g); if (!L || !L.length) return false
    let bi = 0, bs = -1
    for (let k = 0; k < Math.min(L.length, 300); k++) {
      const e = L[k].score * Math.pow(pen, shopN.get(L[k].doc.id) || 0)
      if (e > bs) { bs = e; bi = k }
    }
    const p = L.splice(bi, 1)[0]; out.push(p); shopN.set(p.doc.id, (shopN.get(p.doc.id) || 0) + 1)
    return true
  }
  for (let round = 0; out.length < 160; round++) {
    let any = false
    // round 1: the lead group's extra slots are spread over the first row (meat, meat, coffee, meat, chocolate...)
    const seq: string[] = []
    seq.push(...groups)
    if (round === 0) for (const g of groups) {
      const n = first.get(g) || 1, at = seq.indexOf(g)
      for (let k = 1; k < n; k++) seq.splice(Math.min(seq.length, at + 2 * k - 1), 0, g)
    }
    // the lead group's first-round slots: its best shop may take two (several steaks from the butcher)
    for (const g of seq) if (take(g, round === 0 && (first.get(g) || 1) > 1 ? 0.85 : 0.6)) any = true
    if (!any) break
  }
  const rest = [...byG.values()].flat().concat(other).sort((a, b) => b.score - a.score)
  return out.concat(diversify(rest), diversify(weak))
}

/** Greedy re-order: at most 2 items per shop in the first 24 slots, 4 in the first 48, then anything, as long as other shops
 *  have comparably strong items (keeps score order otherwise). */
function diversify(sorted: ProductHit[]): ProductHit[] {
  const out: ProductHit[] = [], count = new Map<string, number>()
  let rest = sorted
  while (rest.length) {
    const pos = out.length, cap = pos < 24 ? 2 : pos < 48 ? 4 : Infinity
    // next item from a shop that hasn't hit its cap - unless that item is much weaker than the best one left,
    // then the strong item goes first anyway (5 real ribeyes beat loosely related "beef" items)
    let k = rest.findIndex(p => (count.get(p.doc.id) || 0) < cap)
    if (k < 0 || rest[k].score < 0.5 * rest[0].score) k = 0
    const p = rest[k]; out.push(p); count.set(p.doc.id, (count.get(p.doc.id) || 0) + 1)
    rest = rest.slice(0, k).concat(rest.slice(k + 1))
  }
  return out
}

const FIELDS: FieldName[] = ['name', 'tags', 'sells', 'catalog', 'products', 'description', 'category']
const ROW = FIELDS.length + 1
/** Deploy-time postings: terms + one Int32Array of rows [docIdx, tf per field...]; per-term Maps are built on first use. */
export type CompactPostings = { terms: string[]; off: Int32Array; rows: Int32Array }
class LazyPostings extends Map<string, Map<number, Posting>> {
  private ix = new Map<string, number>()
  constructor(private cp: CompactPostings) {
    super()
    cp.terms.forEach((t, i) => this.ix.set(t, i))
  }
  get(k: string) {
    let m = super.get(k)
    if (m) return m
    const ti = this.ix.get(k)
    if (ti === undefined) return undefined
    m = new Map()
    const { off, rows } = this.cp
    for (let r = off[ti]; r < off[ti + 1]; r++) {
      const b = r * ROW, tf: Posting['tf'] = {}
      for (let f = 0; f < FIELDS.length; f++) if (rows[b + 1 + f]) tf[FIELDS[f]] = rows[b + 1 + f]
      m.set(rows[b], { tf })
    }
    super.set(k, m)
    return m
  }
  has(k: string) { return this.ix.has(k) }
  get size() { return this.ix.size }
  keys() { return this.ix.keys() }
  dfOf(i: number) { return this.cp.off[i + 1] - this.cp.off[i] }
  *entries(): IterableIterator<[string, Map<number, Posting>]> { for (const k of this.ix.keys()) yield [k, this.get(k)!] }
  [Symbol.iterator]() { return this.entries() }
  values() { const self = this; return (function* () { for (const k of self.ix.keys()) yield self.get(k)! })() }
  forEach(cb: (v: Map<number, Posting>, k: string, m: Map<string, Map<number, Posting>>) => void) { for (const [k, v] of this.entries()) cb(v, k, this) }
}

export class SearchIndex {
  docs: SearchDoc[]
  postings = new Map<string, Map<number, Posting>>()   // term -> docIdx -> field tf
  df = new Map<string, number>()
  vocabByLen = new Map<number, string[]>()
  synMap = new Map<string, Set<string>>()               // stemmed term -> synonyms (stemmed)
  broader = new Map<string, string[]>()
  translate = new Map<string, string[]>()               // normalized query token -> english index terms
  suggestTerms: { term: string; label: string; df: number }[] = []
  N: number

  /** snap = postings built at deploy time by search-build/build-search-snapshot.ts (same code, same docs): skips the
   *  ~0.7-1.1 s tokenising of every shop's catalogue text on a cold start. */
  constructor(docs: SearchDoc[], snap?: { postings: CompactPostings; suggestTerms?: { term: string; label: string; df: number }[] }) {
    this.docs = docs
    this.N = docs.length
    if (snap) {
      const lp = new LazyPostings(snap.postings)
      this.postings = lp
      snap.postings.terms.forEach((t, i) => this.df.set(t, lp.dfOf(i)))
    } else {
      docs.forEach((d, i) => this.add(d, i))
      for (const [t, m] of this.postings) this.df.set(t, m.size)
    }
    for (const t of this.postings.keys()) {
      if (t.includes(' ')) continue
      const arr = this.vocabByLen.get(t.length) || []; arr.push(t); this.vocabByLen.set(t.length, arr)
    }
    for (const g of SYNONYM_GROUPS) {
      const st = g.map(x => tokens(x).join(' ')).filter(Boolean)
      for (const a of st) {
        const set = this.synMap.get(a) || new Set<string>()
        for (const b of st) if (b !== a) set.add(b)
        this.synMap.set(a, set)
      }
    }
    for (const [k, v] of Object.entries(BROADER)) this.broader.set(tokens(k).join(' '), v.map(x => tokens(x).join(' ')))
    const allTranslate = { ...TRANSLATE, ...I18N_TERMS }
    for (const [k, v] of Object.entries(allTranslate)) {
      const key = tokens(k).join(' ')
      if (!key) continue
      const dest = v.map(x => tokens(x).join(' ')).filter(Boolean)
      const cur = this.translate.get(key) || []
      for (const d of dest) if (!cur.includes(d)) cur.push(d)
      this.translate.set(key, cur)
    }
    if (snap?.suggestTerms) { this.suggestTerms = snap.suggestTerms; return }
    // autocomplete vocabulary = curated tags (original casing) weighted by how many shops have them
    const tagCount = new Map<string, { label: string; n: number }>()
    for (const d of docs) for (const t of new Set((d.tags || []).map(x => x.trim()).filter(Boolean))) {
      const k = normalize(t); const e = tagCount.get(k)
      if (e) e.n++; else tagCount.set(k, { label: t.toLowerCase(), n: 1 })
    }
    this.suggestTerms = [...tagCount.entries()].map(([term, v]) => ({ term, label: v.label, df: v.n })).sort((a, b) => b.df - a.df)
  }

  /** compact postings for search-build/build-search-snapshot.ts */
  snapshotPostings(): CompactPostings {
    const terms: string[] = []
    let n = 0
    for (const m of this.postings.values()) n += m.size
    const off = new Int32Array(this.postings.size + 1), rows = new Int32Array(n * ROW)
    let r = 0
    for (const [g, m] of this.postings) {
      off[terms.length] = r
      terms.push(g)
      for (const [i, p] of m) {
        rows[r * ROW] = i
        for (let f = 0; f < FIELDS.length; f++) rows[r * ROW + 1 + f] = p.tf[FIELDS[f]] || 0
        r++
      }
    }
    off[terms.length] = r
    return { terms, off, rows }
  }

  private add(d: SearchDoc, i: number) {
    const fields: [FieldName, string][] = [
      ['name', d.name || ''],
      ['tags', (d.tags || []).join(' | ')],
      ['sells', d.sells || ''],
      ['catalog', (d.cat || []).join(' | ')],
      ['products', (d.products || []).join(' | ')],
      ['description', d.description || ''],
      ['category', d.category || ''],
    ]
    for (const [f, text] of fields) {
      // split on separators so bigrams don't cross item boundaries
      const parts = text.split(/[|,;\n]/)
      const ctx = f === 'tags' || f === 'catalog' || f === 'products' || f === 'sells'
      for (const p of parts) {
        const tk = tokens(p)
        const accessory = ctx && tk.some(t => ACCESSORY_TERMS.has(t))
        for (const g of grams(tk)) {
        if (accessory && DEVICE_TERMS.has(g)) continue   // "phone case" is not a phone
        let m = this.postings.get(g); if (!m) { m = new Map(); this.postings.set(g, m) }
        let post = m.get(i); if (!post) { post = { tf: {} }; m.set(i, post) }
        post.tf[f] = (post.tf[f] || 0) + 1
        }
      }
    }
    // also index the bare domain words (e.g. "bitrefill")
    if (d.website) {
      try {
        const host = new URL(d.website.startsWith('http') ? d.website : 'https://' + d.website).hostname.replace(/^www\./, '')
        const base = host.split('.')[0]
        let m = this.postings.get(base); if (!m) { m = new Map(); this.postings.set(base, m) }
        let post = m.get(i); if (!post) { post = { tf: {} }; m.set(i, post) }
        post.tf.name = (post.tf.name || 0) + 1
      } catch { /* ignore */ }
    }
  }

  idf(t: string) { const df = this.df.get(t) || 0; return Math.log(1 + (this.N - df + 0.5) / (df + 0.5)) }

  fuzzy(t: string): { term: string; dist: number }[] {
    if (t.length < 4 || /\d/.test(t)) return []
    const max = t.length >= 8 ? 2 : 1
    const out: { term: string; dist: number }[] = []
    for (let L = t.length - max; L <= t.length + max; L++) {
      for (const v of this.vocabByLen.get(L) || []) {
        if (v[0] !== t[0] && max === 1) continue
        const d = editDistance(t, v, max)
        if (d <= max && d > 0) out.push({ term: v, dist: d })
      }
    }
    return out.sort((a, b) => a.dist - b.dist || (this.df.get(b.term) || 0) - (this.df.get(a.term) || 0)).slice(0, 6)
  }

  prefix(t: string, limit = 12): string[] {
    if (t.length < 2) return []
    const out: string[] = []
    for (const v of this.postings.keys()) if (v.startsWith(t) && v !== t) out.push(v)
    return out.sort((a, b) => (this.df.get(b) || 0) - (this.df.get(a) || 0)).slice(0, limit)
  }

  /** Cross-language variants for one token / bigram (lib/search/xlang.ts) plus the English synonyms of its pivot. */
  xlTerm(t: string, lang?: string, forms = false): Map<string, number> | null {
    if (!xlHas(t)) return null
    const x = xlVariants(t, lang)
    if (!x || !x.variants.size) return null
    // shop-level ranking only gets the English pivot + same-language inflections; third-language forms are for
    // product titles (lib/search/product-store.ts), so English shop scores do not move
    const v = new Map([...x.variants].filter(([, w]) => forms || w !== XL_FORM))
    if (!v.size) return null
    if (x.pivot) {
      for (const s of this.synMap.get(x.pivot) || []) if (!v.has(s) && s !== t) v.set(s, XL_SYN)
      for (const s of this.broader.get(x.pivot) || []) if (!v.has(s) && s !== t) v.set(s, 0.4)
    }
    return v
  }

  /** Expand a query into concepts; each concept = list of (term, weight). */
  expand(q: string, opts: { prefixLast?: boolean; lang?: string; xlForms?: boolean } = {}) {
    let toks = tokens(q)
    const content = toks.filter(t => !STOPWORDS.has(t))
    if (content.length) toks = content
    const concepts: { label: string; variants: Map<string, number> }[] = []
    const used = new Set<number>()
    // bigram concepts first (e.g. "gift card", "olive oil", "hot sauce")
    for (let i = 0; i + 1 < toks.length; i++) {
      const bg = toks[i] + ' ' + toks[i + 1]
      const xb = this.xlTerm(bg, opts.lang, opts.xlForms)
      if (this.postings.has(bg) || this.synMap.has(bg) || this.broader.has(bg) || this.translate.has(bg) || xb) {
        const v = new Map<string, number>([[bg, 1.15]])
        for (const tr of this.translate.get(bg) || []) v.set(tr, Math.max(v.get(tr) || 0, XL_PIVOT))
        if (xb) for (const [s, w] of xb) if ((v.get(s) || 0) < w) v.set(s, w)
        for (const s of this.synMap.get(bg) || []) v.set(s, Math.max(v.get(s) || 0, 0.55))
        for (const s of this.broader.get(bg) || []) v.set(s, Math.max(v.get(s) || 0, 0.45))
        concepts.push({ label: bg, variants: v }); used.add(i); used.add(i + 1)
      }
    }
    toks.forEach((t, i) => {
      if (used.has(i)) return
      const v = new Map<string, number>()
      const known = this.postings.has(t)
      if (known) v.set(t, 1)
      const trs = this.translate.get(t) || []
      for (const tr of trs) v.set(tr, Math.max(v.get(tr) || 0, XL_PIVOT))
      const xv = this.xlTerm(t, opts.lang, opts.xlForms)
      if (xv) for (const [s, w] of xv) if ((v.get(s) || 0) < w) v.set(s, w)
      for (const s of this.synMap.get(t) || []) v.set(s, Math.max(v.get(s) || 0, 0.55))
      for (const s of this.broader.get(t) || []) v.set(s, Math.max(v.get(s) || 0, 0.45))
      const isLast = i === toks.length - 1
      // a dictionary word in another language is not a typo ('libros' is not 'litros')
      if ((!known || (this.df.get(t) || 0) < 2) && !xv && !trs.length) {
        for (const f of this.fuzzy(t)) if (!v.has(f.term)) {
          v.set(f.term, f.dist === 1 ? 0.8 : 0.6)
          for (const s of this.synMap.get(f.term) || []) if (!v.has(s)) v.set(s, 0.4)
          for (const s of this.broader.get(f.term) || []) if (!v.has(s)) v.set(s, 0.35)
        }
      }
      if ((opts.prefixLast && isLast) || (!known && v.size === 0)) {
        for (const p of this.prefix(t)) if (!v.has(p)) v.set(p, opts.prefixLast && isLast ? 0.85 : 0.6)
      }
      if (v.size) concepts.push({ label: t, variants: v })
      else concepts.push({ label: t, variants: new Map() })
    })
    return concepts
  }

  search(q: string, opts: { prefixLast?: boolean; filter?: (d: SearchDoc) => boolean; limit?: number; lang?: string } = {}): SearchHit[] {
    const concepts = this.expand(q, opts)
    if (!concepts.length) return []
    const acc = new Map<number, { score: number; hitConcepts: number; exact: number; terms: Set<string>; fields: Set<FieldName> }>()
    const variantSets = concepts.filter(c => c.variants.size).map(c => c.variants)
    for (const c of concepts) {
      const best = new Map<number, { s: number; term: string; field: FieldName; w: number }>()
      for (const [term, w] of c.variants) {
        const m = this.postings.get(term); if (!m) continue
        const idf = this.idf(term)
        for (const [di, p] of m) {
          let s = 0; let bf: FieldName = 'description'; let bfs = 0
          for (const f of Object.keys(p.tf) as FieldName[]) {
            const tf = p.tf[f]!
            const sat = tf / (tf + (f === 'products' || f === 'catalog' ? 2.0 : 0.8))
            const fs = FIELD_WEIGHT[f] * sat
            s += fs; if (fs > bfs) { bfs = fs; bf = f }
          }
          s = s * idf * w
          const cur = best.get(di)
          if (!cur || s > cur.s) best.set(di, { s, term, field: bf, w: Math.max(w, cur?.w || 0) })
          else if (w > cur.w) cur.w = w
        }
      }
      for (const [di, b] of best) {
        const a = acc.get(di) || { score: 0, hitConcepts: 0, exact: 0, terms: new Set<string>(), fields: new Set<FieldName>() }
        a.score += b.s; a.hitConcepts++; a.terms.add(b.term); a.fields.add(b.field); if (b.w >= 0.9) a.exact++
        acc.set(di, a)
      }
    }
    const qt = tokens(q)
    const deviceQuery = qt.some(t => DEVICE_TERMS.has(t)) && !qt.some(t => ACCESSORY_TERMS.has(t))
    const hits: SearchHit[] = []
    const nC = concepts.filter(c => c.variants.size).length || 1
    let nExact = 0; for (const a of acc.values()) if (a.exact === nC) nExact++
    const exactTerms = new Set<string>(); for (const c of concepts) for (const [t, w] of c.variants) if (w >= 0.9) exactTerms.add(t)
    for (const [di, a] of acc) {
      const d = this.docs[di]
      if (opts.filter && !opts.filter(d)) continue
      let score = a.score * Math.pow(a.hitConcepts / nC, 1.5)
      if (a.hitConcepts === nC && nC > 1) score *= 1.25
      if (d.siteStatus === 'dead') score *= 0.5
      // when enough shops have the exact word (e.g. "airpods"), shops matching only a looser synonym move down
      if (nExact >= 3 && a.exact < nC) score *= 0.7
      // the query is the shop's main thing (first clause of its 'sells' summary), e.g. "clothing" for a clothing shop
      const head = new Set(grams(tokens((d.sells || '').split(/[,:;(]/)[0])))
      if ([...exactTerms].some(t => head.has(t))) score *= nC === 1 ? 1.5 : 1.2
      // product-specific: one real catalog item matches every word of a multi-word query ("iphone 15", "ledger nano")
      const prods = this.matchItems(di, variantSets)
      if (variantSets.length > 1 && prods.full) score *= 1.35
      // someone typing "iphone" wants iPhone sellers before iPhone-case sellers
      if (deviceQuery) {
        const top = (d.tags || []).slice(0, 8)   // main concepts come first; brand tags come later
        const deviceSeller = top.some(t => DEVICE_SELLER_TAGS.has(t))
        if (!deviceSeller) score *= 0.4
        if (!deviceSeller && top.slice(0, 6).some(t => ACCESSORY_SELLER_TAGS.has(t))) score *= 0.6
      }
      hits.push({ doc: d, score, matched: this.matchedStrings(d, a.terms), reasons: this.reasonText(a.fields, a.terms), products: prods.items })
    }
    hits.sort((x, y) => y.score - x.score || x.doc.name.localeCompare(y.doc.name))
    // Tie-break only (order, never the score or the cut): a shop with an affiliate entry sorts x1.04 when it is already
    // within 25% of the best match, so it can only pass an almost equally good shop.
    const best = hits[0]?.score || 0
    if (best > 0 && hits.some(h => h.score >= best * 0.75 && hasAffiliate(h.doc.id, h.doc.website || ''))) {
      const key = (h: SearchHit) => h.score >= best * 0.75 && hasAffiliate(h.doc.id, h.doc.website || '') ? h.score * AFFILIATE_RANK_MULT : h.score
      hits.sort((x, y) => key(y) - key(x) || y.score - x.score || x.doc.name.localeCompare(y.doc.name))
    }
    // drop the long tail of very weak matches when there are strong ones
    const top = best
    const cut = hits.filter(h => h.score >= top * 0.08)
    return opts.limit ? cut.slice(0, opts.limit) : cut
  }

  /** Store-style product search: individual catalog items across all matching shops, best first.
   *  Only items with a real page link. Diversified so one shop can't flood the top rows; items with a photo come first. */
  // product taxonomy (from the index): node ids like 'food/meat', and broad search words -> [node, weight][]
  taxo: string[] = []
  taxoLabel: string[] = []
  broad: Record<string, [string, number][]> = {}
  broadGeneric = new Set<string>()
  broadLead: Record<string, [string, number][]> = {}
  hero: Record<string, string> = {}
  private heroSet: Map<number, Set<string>> | null = null

  private domCache = new Map<string, { top: string; share: number }>()
  /** The shop's dominant top-level category and its share of the shop's linked products. */
  domTop(d: SearchDoc) {
    let r = this.domCache.get(d.id)
    if (!r) {
      const c = new Map<string, number>(); let n = 0
      ;(d.catc || []).forEach((v, i) => { if (v >= 0 && (d.catp || [])[i]) { const t = this.taxo[v % 100].split('/')[0]; c.set(t, (c.get(t) || 0) + 1); n++ } })
      let top = '', m = 0; for (const [t, k] of c) if (k > m) { m = k; top = t }
      r = { top, share: n ? m / n : 0 }; this.domCache.set(d.id, r)
    }
    return r
  }

  /** Words that best stand for a sub-category when browsing broadly (a steak for meat) - node index -> words. */
  heroWords(node: number): Set<string> | undefined {
    if (!this.heroSet) {
      this.heroSet = new Map()
      for (const [g, ws] of Object.entries(this.hero)) {
        const set = new Set(ws.split(' '))
        this.taxo.forEach((t, i) => { if (t === g || t.startsWith(g + '/')) this.heroSet!.set(i, set) })
      }
    }
    return this.heroSet.get(node)
  }
  groupOf(node: number | undefined): string { return node === undefined || node < 0 ? '' : this.taxo[node].split('/').slice(0, 2).join('/') }

  /** Broad words in the query ("food", "drinks", "electronics") -> weight per taxonomy node index (children included). */
  broadNodes(q: string, lang?: string): Map<number, number> {
    const out = new Map<number, number>()
    if (!this.taxo.length) return out
    const words = normalize(q).split(' ').filter(Boolean)
    const entries: [string, number][] = []
    const pivots: string[] = []
    for (let i = 0; i < words.length; i++) {
      const two = i + 1 < words.length ? words[i] + ' ' + words[i + 1] : ''
      const w = words[i]
      const e = (two && this.broad[two]) || this.broad[w] || (w.endsWith('s') ? this.broad[w.slice(0, -1)] : undefined)
      if (e) entries.push(...e)
      else if (lang !== '-') {
        // a category word in another language: use its English equivalent's categories ('pescado' -> fish, 'Gutschein' -> gift card)
        const p = (two && xlPivot(tokens(two).join(' '), lang)) || xlPivot(stem(w), lang)
        if (p) pivots.push(p)
      }
    }
    // general node first, then more specific overrides ("food" 1.0 but "food/alcohol" 0.55)
    entries.sort((a, b) => a[0].split('/').length - b[0].split('/').length)
    for (const [node, w] of entries) this.taxo.forEach((t, i) => { if (t === node || t.startsWith(node + '/')) out.set(i, w) })
    for (const p of pivots) {
      let m = this.broadNodes(p, '-')
      if (!m.size && !p.includes(' ')) m = this.broadNodes(p + 's', '-')   // pivots are stemmed ('headphone')
      for (const [n, w] of m) if (!out.has(n)) out.set(n, w)
    }
    return out
  }

  /** Store-style product search: individual catalog items across all matching shops, best first.
   *  Only items with a real page link. Exact title matches first; for broad words ("food") also every product whose
   *  category is under that part of the taxonomy (steaks, coffee, honey...). Diversified across shops (and, for broad
   *  queries, sub-categories); items with a photo come first. */
  searchProducts(q: string, opts: { filter?: (d: SearchDoc) => boolean } = {}): { products: ProductHit[]; hits: SearchHit[] } {
    const hits = this.search(q, { filter: opts.filter })
    const nodeW = this.broadNodes(q)
    const isBroad = nodeW.size > 0
    // "food", "electronics": category-only words -> mix categories. "coffee", "wine", "shoes": real product words ->
    // title matches first, then the rest of the category
    const qw = normalize(q).split(' ').filter(Boolean)
    const isGeneric = isBroad && qw.every(w => this.broadGeneric.has(w) || this.broadGeneric.has(w.replace(/s$/, '')))
    if (!hits.length && !isBroad) return { products: [], hits }
    // item-level matching works word by word: "iphone case" must match "iPhone 17 Rugged Case" (the shop-level
    // search may have merged the two words into one phrase concept)
    const variantSets: Map<string, number>[] = []
    for (const c of this.expand(q)) {
      if (!c.variants.size) continue
      if (c.label.includes(' ')) for (const w of c.label.split(' ')) { const e = this.expand(w)[0]; if (e?.variants.size) variantSets.push(e.variants) }
      else variantSets.push(c.variants)
    }
    const nV = variantSets.length || 1
    const qt = new Set(tokens(q))
    const wantsAcc = [...qt].some(t => ACCESSORY_TERMS.has(t)) || QUERY_ACC_RE.test(q)
    const top = hits.reduce((m, h) => Math.max(m, h.score), 0) || 1
    const docIdx = new Map<SearchDoc, number>(); this.docs.forEach((d, i) => docIdx.set(d, i))
    const best = new Map<string, ProductHit>()
    const put = (p: ProductHit) => { const k = p.doc.id + '|' + p.path; const c = best.get(k); if (!c || p.score > c.score) best.set(k, p) }
    const common = (d: SearchDoc, i: number, title: string, s: number, accSet: Set<number>, node = -1) => {
      if (i < (d.catn || 0)) s *= 0.7                        // a category page is less useful than a product
      if (isBroad && node >= 0) {                            // "food", "meat": a steak stands for meat better than stew cubes
        const hw = this.heroWords(node)
        if (hw && tokens(title).some(t => hw.has(t))) s *= 1.6
      }
      if (isBroad) { if (title.length < 12) s *= 0.8 }       // browsing a category: one-word titles ("Marble", "Decaf") say little
      else s *= 1 - Math.min(0.25, title.length / 400)       // tighter titles first
      const tt = tokens(title)
      if (tt.some(t => MERCH_TERMS.has(t) && !qt.has(t))) s *= 0.5   // "coffee" -> coffee before coffee mugs and t-shirts
      // accessories (title / vendor / product-type / brand cues, see tools/catalog.py is_accessory) go below the real thing
      // unless the query asks for one ("iphone case", "belkin", "usb c hub")
      if (!wantsAcc && (accSet.has(i) || tt.some(t => ACCESSORY_TERMS.has(t)))) s *= 0.3
      return s
    }
    // 1) title matches in shops that match the query
    for (const h of hits) {
      const di = docIdx.get(h.doc)!
      const d = h.doc, cat = d.cat || [], cp = d.catp || [], ci = d.cati || [], cc = d.catc || []
      const accSet = new Set(d.cata || [])
      const docF = Math.pow(h.score / top, 0.75)   // shop relevance (device sellers before accessory shops for "iphone")
      this.scoreItems(di, variantSets, 0.45)       // also broader matches ("beef" for "ribeye"); they rank below exact ones
        .filter(x => cp[x.i])
        .map(x => {
          const title = cat[x.i]
          let s = Math.pow(x.n / nV, 2) * docF
          if (x.ex === nV) s *= 1.3
          // broad query: a title match outside the asked-for category ("dog food" for "food", "drinks" on a mug) goes lower
          const node = cc[x.i] >= 0 ? cc[x.i] % 100 : -1
          if (isBroad) s *= node < 0 ? 0.5 : !nodeW.has(node) ? 0.35 : isGeneric ? 0.6 : 1   // generic word: in-category title matches mix with category items
          s = common(d, x.i, title, s, accSet, node)
          return { title, path: cp[x.i], img: ci[x.i] ? (d.imgp || '') + ci[x.i] : '', doc: d, score: s, node, price: (d.catPrice && d.catPrice[x.i]) || '', currency: (d.catCur && d.catCur[x.i]) || '', stock: (d.catStock && d.catStock[x.i]) || '' }
        })
        .sort((a, b) => b.score - a.score).forEach(put)
    }
    // 2) broad query: every product filed under the asked-for categories, in every shop
    const hitF = new Map<SearchDoc, number>(); for (const h of hits) hitF.set(h.doc, h.score / top)
    if (isBroad) {
      for (const d of this.docs) {
        if (opts.filter && !opts.filter(d)) continue
        if (d.siteStatus === 'dead') continue
        const cc = d.catc || []; if (!cc.length) continue
        const cat = d.cat || [], cp = d.catp || [], ci = d.cati || []
        const accSet = new Set(d.cata || [])
        let nIn = 0, nAll = 0
        for (let i = 0; i < cc.length; i++) if (cp[i]) { nAll++; if (cc[i] >= 0 && nodeW.has(cc[i] % 100)) nIn++ }
        if (!nIn) continue
        // shops with a real range in that category, and specialists (a butcher for "food"), before shops with one stray item
        const shopF = 0.7 + 0.15 * Math.min(1, Math.log10(1 + nIn) / 2) + 0.15 * (nIn / nAll)
          * (1 + 0.1 * (hitF.get(d) || 0))   // the shop itself matches the word ("food" in its description) - a small nudge
        const items: ProductHit[] = []
        for (let i = 0; i < cc.length; i++) {
          if (cc[i] < 0 || !cp[i]) continue
          const node = cc[i] % 100, w = nodeW.get(node); if (!w) continue
          let srcF = cc[i] >= 200 ? 0.45 : cc[i] >= 100 ? 0.85 : 1     // the title says it > the shop's own category > guessed from the shop
          // a stray keyword in a specialist shop ("Lamb" the artist in an art shop, a "Wine Red" ruby at a gem dealer)
          const dom = this.domTop(d)
          if (dom.share >= 0.6 && this.taxo[node].split('/')[0] !== dom.top) srcF *= 0.55
          const s = common(d, i, cat[i], 0.6 * w * srcF * shopF, accSet, node)
          items.push({ title: cat[i], path: cp[i], img: ci[i] ? (d.imgp || '') + ci[i] : '', doc: d, score: s, node, price: (d.catPrice && d.catPrice[i]) || '', currency: (d.catCur && d.catCur[i]) || '', stock: (d.catStock && d.catStock[i]) || '' })
        }
        items.sort((a, b) => b.score - a.score).forEach(put)
      }
    }
    const all = [...best.values()].sort((a, b) => b.score - a.score)
    const withImg = all.filter(p => p.img), noImg = all.filter(p => !p.img)
    // generic browsing words with a lead list ("food", "electronics", "clothes"): rotate across sub-category groups
    let lead: [string, number][] | null = null
    if (isGeneric) for (const w of qw) { const l = this.broadLead[w] || this.broadLead[w.replace(/s$/, '')]; if (l) { lead = l; break } }
    const div = lead ? (L: ProductHit[]) => rotateGroups(L, p => this.groupOf(p.node), lead!) : isGeneric ? diversifyBroad : diversify
    // generic browsing ("pets", "food"): items filed under the asked-for category first; title matches from other
    // categories ("Pet Necklace", "dog food" for food) after them
    const inC = (p: ProductHit) => !isGeneric || (p.node !== undefined && nodeW.has(p.node))
    const parts = [withImg.filter(inC), noImg.filter(inC), withImg.filter(p => !inC(p)), noImg.filter(p => !inC(p))]
    return { products: parts.flatMap(L => div(L)), hits }
  }

  scoreItems(di: number, variantSets: Map<string, number>[], minFrac = 0.5): { i: number; n: number; ex: number }[] {
    const d = this.docs[di]
    const cat = d.cat || []
    if (!cat.length || !variantSets.length) return []
    let g = this.catGrams.get(di)
    if (!g) { g = cat.map(t => new Set(grams(tokens(t)))); this.catGrams.set(di, g) }
    const scored: { i: number; n: number; ex: number }[] = []
    g.forEach((set, i) => {
      let n = 0, ex = 0
      for (const vs of variantSets) {
        let bw = 0
        for (const [t, w] of vs) if (w > bw && set.has(t)) bw = w
        n += bw; if (bw >= 0.9) ex++
      }
      if (n >= minFrac * variantSets.length) scored.push({ i, n, ex })   // skip items that only match a loose broader word
    })
    return scored
  }

  private catGrams = new Map<number, Set<string>[]>()
  /** Catalog items of doc di that match the query; items covering the most query words first, linked pages preferred. */
  matchItems(di: number, variantSets: Map<string, number>[]): { items: { title: string; path: string; img: string; price?: string; currency?: string; stock?: string }[]; full: boolean } {
    const d = this.docs[di]
    const cat = d.cat || []
    const scored = this.scoreItems(di, variantSets)
    if (!scored.length) return { items: [], full: false }
    const maxN = Math.max(...scored.map(x => x.n))
    const cp = d.catp || []
    const best = scored.filter(x => x.n >= maxN * 0.85)
      .sort((a, b) => b.n - a.n || (cp[b.i] ? 1 : 0) - (cp[a.i] ? 1 : 0) || ((d.cati || [])[b.i] ? 1 : 0) - ((d.cati || [])[a.i] ? 1 : 0) || cat[a.i].length - cat[b.i].length)
    const ci = d.cati || []
    return { items: best.slice(0, 3).map(x => ({ title: cat[x.i], path: cp[x.i] || '', img: ci[x.i] ? (d.imgp || '') + ci[x.i] : '', price: (d.catPrice && d.catPrice[x.i]) || '', currency: (d.catCur && d.catCur[x.i]) || '', stock: (d.catStock && d.catStock[x.i]) || '' })), full: scored.some(x => x.ex === variantSets.length) }
  }

  matchedStrings(d: SearchDoc, terms: Set<string>): string[] {
    const out: string[] = []
    const pools = [d.tags || [], d.cat || [], d.products || []]
    for (const pool of pools) for (const s of pool) {
      if (out.length >= 6) break
      const g = new Set(grams(tokens(s)))
      for (const t of terms) if (g.has(t)) { if (!out.some(o => o.toLowerCase() === s.toLowerCase())) out.push(s); break }
    }
    return out
  }

  reasonText(fields: Set<FieldName>, terms: Set<string>): string[] {
    const labels = [...new Set([...fields].map(f => FIELD_LABEL[f]))]
    return labels.map(l => `matches ${[...terms].slice(0, 3).join(', ')} in ${l}`)
  }

  /** Autocomplete: keyword completions + top businesses. */
  suggest(q: string, filter?: (d: SearchDoc) => boolean) {
    const nq = normalize(q)
    const last = nq.split(' ').pop() || ''
    const terms: string[] = []
    if (nq.length >= 2) {
      for (const t of this.suggestTerms) {
        if (terms.length >= 6) break
        if (t.term.startsWith(nq) || (nq.length >= 3 && t.term.split(' ').some(w => w.startsWith(last)) && t.term.includes(nq.split(' ')[0]))) terms.push(t.label)
      }
    }
    const businesses = this.search(q, { prefixLast: true, filter, limit: 8 })
    return { terms, businesses }
  }
}
