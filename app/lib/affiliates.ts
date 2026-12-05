/** Rewrite outbound shop/product URLs through a confirmed affiliate link.
 *
 * Canonical config: data/affiliate_links.json, copied to app/data/ at build.
 * Raw crawled catalogs, search-index website/base/paths, and gift-card offer
 * files stay unchanged. Apply only when emitting a user-facing URL.
 */
import rawConfig from '@/data/affiliate_links.json'

export type AffiliateKind = 'product' | 'shop'

export type AffiliateEntry =
  | { mode: 'param'; param: string; value: string; extra?: Record<string, string> }
  | { mode: 'template'; template: string }
  | { mode: 'shop_only'; url: string }

function normHost(host: string): string {
  let h = (host || '').trim().toLowerCase().replace(/\.+$/, '')
  if (h.startsWith('www.')) h = h.slice(4)
  return h
}

export function hostOf(url: string): string {
  if (!url) return ''
  let raw = url.trim()
  if (!raw) return ''
  if (!raw.includes('://')) raw = 'https://' + raw
  try {
    return normHost(new URL(raw).hostname)
  } catch {
    return ''
  }
}

function looksLikeEntry(data: unknown): data is { mode: string } {
  return !!data && typeof data === 'object' && typeof (data as any).mode === 'string'
}

function normalizeEntry(entry: unknown): AffiliateEntry | null {
  if (!entry || typeof entry !== 'object') return null
  const e = entry as Record<string, unknown>
  const mode = String(e.mode || '').trim()
  if (mode === 'param') {
    const param = String(e.param || '').trim()
    const value = e.value == null ? '' : String(e.value)
    if (!param || !value) return null
    const out: { mode: 'param'; param: string; value: string; extra?: Record<string, string> } = { mode: 'param', param, value }
    if (e.extra && typeof e.extra === 'object' && !Array.isArray(e.extra)) {
      const extra: Record<string, string> = {}
      for (const [k, v] of Object.entries(e.extra as Record<string, unknown>)) {
        const ks = String(k).trim()
        if (!ks || v == null || String(v) === '') continue
        if (ks.toLowerCase() === param.toLowerCase()) continue
        extra[ks] = String(v)
      }
      if (Object.keys(extra).length) out.extra = extra
    }
    return out
  }
  if (mode === 'template') {
    const template = String(e.template || '').trim()
    if (!template || (!template.includes('{url_encoded}') && !template.includes('{url}'))) return null
    return { mode: 'template', template }
  }
  if (mode === 'shop_only') {
    const url = String(e.url || '').trim()
    if (!url) return null
    return { mode: 'shop_only', url }
  }
  return null
}

function loadConfig(): Record<string, AffiliateEntry> {
  const data = rawConfig as Record<string, unknown>
  if (!data || typeof data !== 'object') return {}
  let src: Record<string, unknown> = data
  if (data.links && typeof data.links === 'object' && !looksLikeEntry(data)) {
    src = data.links as Record<string, unknown>
  }
  const out: Record<string, AffiliateEntry> = {}
  for (const [key, entry] of Object.entries(src)) {
    if (!key || key.startsWith('_')) continue
    const parsed = normalizeEntry(entry)
    if (parsed) out[key] = parsed
  }
  return out
}

const CONFIG: Record<string, AffiliateEntry> = loadConfig()

export function affiliateConfig(): Record<string, AffiliateEntry> {
  return CONFIG
}

export function lookupAffiliate(shopId?: string, url?: string): { key: string; entry: AffiliateEntry } | null {
  if (shopId && CONFIG[shopId]) return { key: shopId, entry: CONFIG[shopId] }
  const host = hostOf(url || '')
  if (!host) return null
  if (CONFIG[host]) return { key: host, entry: CONFIG[host] }
  const www = 'www.' + host
  if (CONFIG[www]) return { key: www, entry: CONFIG[www] }
  return null
}

function alreadyWrapped(url: string, template: string): boolean {
  try {
    const dest = new URL(url)
    const prefix = template.split('{')[0]
    const src = new URL(prefix.includes('://') ? prefix : 'https://invalid.example/')
    if (dest.hostname && src.hostname && normHost(dest.hostname) === normHost(src.hostname)) return true
  } catch {
    return false
  }
  return false
}

function applyParam(url: string, param: string, value: string, extra?: Record<string, string>): string {
  const u = new URL(url)
  const drop: string[] = []
  const extraKeys = new Set(Object.keys(extra || {}).map((k) => k.toLowerCase()))
  u.searchParams.forEach((_v, k) => {
    const lk = k.toLowerCase()
    if (lk === param.toLowerCase() || extraKeys.has(lk)) drop.push(k)
  })
  for (const k of drop) u.searchParams.delete(k)
  u.searchParams.append(param, value)
  if (extra) {
    for (const [k, v] of Object.entries(extra)) {
      if (!k || v == null || k.toLowerCase() === param.toLowerCase()) continue
      u.searchParams.append(k, v)
    }
  }
  return u.toString()
}

function applyTemplate(url: string, template: string): string {
  if (alreadyWrapped(url, template)) return url
  const encoded = encodeURIComponent(url)
  return template.split('{url_encoded}').join(encoded).split('{url}').join(url)
}

/** User-facing outbound URL. kind='shop' is the visit / homepage link. */
export function applyAffiliate(url: string, shopId?: string, kind: AffiliateKind = 'product', website?: string, base?: string): string {
  const raw = (url || '').trim()
  if (!raw) return url || ''
  if (raw.startsWith('/') && !raw.startsWith('//')) return raw
  if (!Object.keys(CONFIG).length) return raw
  const hit =
    lookupAffiliate(shopId, raw.includes('://') || raw.startsWith('//') ? raw : (website || raw)) ||
    lookupAffiliate(shopId, raw) ||
    (base ? lookupAffiliate(shopId, base) : null)
  if (!hit) return raw
  const { entry } = hit
  if (entry.mode === 'shop_only') {
    return kind === 'shop' ? entry.url : raw
  }
  let abs = raw
  if (!abs.startsWith('http://') && !abs.startsWith('https://')) {
    if (abs.startsWith('//')) abs = 'https:' + abs
    else {
      const root = (base || website || '').replace(/\/$/, '')
      if (!root) return raw
      abs = root + (abs.startsWith('/') ? abs : '/' + abs)
    }
  }
  try {
    if (entry.mode === 'param') return applyParam(abs, entry.param, entry.value, entry.extra)
    return applyTemplate(abs, entry.template)
  } catch {
    return raw
  }
}

export function isAffiliated(url?: string, shopId?: string, kind: AffiliateKind = 'product'): boolean {
  if (!Object.keys(CONFIG).length) return false
  const hit = lookupAffiliate(shopId, url) || (url ? lookupAffiliate(shopId, url) : null)
  if (!hit) return false
  if (hit.entry.mode === 'shop_only' && kind !== 'shop') return false
  return true
}

export function shopVisitUrl(d: { id: string; website?: string | null; base?: string }): string {
  const site = (d.website || '').trim()
  if (!site) return ''
  return applyAffiliate(site, d.id, 'shop', site, d.base)
}

export function outboundRel(shopId?: string, url?: string, kind: AffiliateKind = 'product'): string {
  return isAffiliated(url, shopId, kind) ? 'sponsored noopener' : 'noopener noreferrer'
}

/** Ranking only: does this shop have an active affiliate entry (by shop id or website host)? */
const RANK_CACHE = new Map<string, boolean>()
export function hasAffiliate(shopId?: string, url?: string): boolean {
  if (process.env.BLS_AFF_RANK === '0' || !Object.keys(CONFIG).length) return false
  const k = (shopId || '') + '|' + (url || '')
  let v = RANK_CACHE.get(k)
  if (v === undefined) { v = !!lookupAffiliate(shopId, url); RANK_CACHE.set(k, v) }
  return v
}

/** Ranking tie-break strength inside an already strong match (x1.04). Pure config, no runtime cost. */
export const AFFILIATE_RANK_MULT = 1.03
