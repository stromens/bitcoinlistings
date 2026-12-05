import { NextRequest, NextResponse } from 'next/server'
import { unstable_cache } from 'next/cache'
import { getGiftOffers } from '@/lib/giftcards'
import type { GiftOffer } from '@/lib/giftcards-shared'
import { applyAffiliate } from '@/lib/affiliates'

export const runtime = 'nodejs'

const TIMEOUT_MS = 8000
const REVALIDATE = 3600
const UA = 'BitcoinListings/1.0 (gift-stock-check; +https://bitcoinlistings.org)'

const BLOCKED_HOSTS = new Set([
  'backend.coinsbee.com',
])

type OfferStock = {
  productUrl: string
  shopName: string
  stock: string
  soldOut: boolean
  source: 'live' | 'stored'
  checkedAt: string
}

function stockFromAvailability(val: unknown): string {
  if (val == null || val === '') return ''
  let raw = ''
  if (typeof val === 'string') raw = val
  else if (typeof val === 'object' && val && ('@id' in (val as any) || 'url' in (val as any))) {
    raw = String((val as any)['@id'] || (val as any).url || '')
  } else raw = String(val)
  const s = raw.toLowerCase().split('/').pop()!.replace(/[^a-z]/g, '')
  if (['outofstock', 'soldout', 'discontinued', 'outofstore'].includes(s)) return 'out'
  if (['instock', 'instoreonly', 'limitedavailability', 'onlineonly', 'instore'].includes(s)) return 'in'
  if (['preorder', 'presale', 'backorder'].includes(s)) return 'preorder'
  return ''
}

function stockFromShopifyProduct(product: any): string {
  if (typeof product?.available === 'boolean') return product.available ? 'in' : 'out'
  const variants = product?.variants || []
  const flags: boolean[] = []
  for (const v of variants) {
    if (!v || v.available === undefined || v.available === null) continue
    flags.push(v.available === true || v.available === 'true')
  }
  if (!flags.length) return ''
  return flags.some(Boolean) ? 'in' : 'out'
}

function stockFromWooProduct(p: any): string {
  if (!p) return ''
  if (p.is_in_stock === false) return 'out'
  const avail = stockFromAvailability(p.availability || p.stock_status)
  if (avail) return avail
  if (p.is_purchasable === false) return 'out'
  if (p.is_in_stock === true) return 'in'
  return ''
}

function combine(flags: string[]): string {
  if (flags.includes('in')) return 'in'
  if (flags.includes('preorder')) return 'preorder'
  if (flags.length && flags.every(s => s === 'out')) return 'out'
  return ''
}

function scriptType(attrs: string): string {
  const m = attrs.match(/type\s*=\s*["']?([^"'\s>]+)/i)
  return (m ? m[1] : '').toLowerCase()
}

function walkScripts(html: string, want: 'ld+json' | 'json'): string[] {
  const out: string[] = []
  const re = /<script([^>]*)>([\s\S]*?)<\/script>/gi
  let m: RegExpExecArray | null
  while ((m = re.exec(html))) {
    const typ = scriptType(m[1] || '')
    if (want === 'ld+json') {
      if (!typ.includes('ld+json')) continue
    } else if (!typ.includes('json') || typ.includes('ld+json')) {
      continue
    }
    const raw = (m[2] || '').trim()
    if (raw) out.push(raw)
  }
  return out
}

function coinsbeeFormVisibleOut(html: string): boolean {
  const m = html.match(/<div[^>]*\bid=["']?out-of-stock-form\b[^>]*>/i)
  if (!m) return false
  const tag = m[0]
  const cls = [
    ...(tag.match(/class=["']([^"']*)["']/i) || []).slice(1),
    ...(tag.match(/\bclass=([\w:-]+)/i) || []).slice(1),
  ].join(' ').toLowerCase()
  if (/\b(d-none|hidden|d-invisible|invisible|sr-only)\b/.test(cls)) return false
  return true
}

function isCoinsBee(url: string): boolean {
  try {
    return new URL(url).hostname.replace(/^www\./, '') === 'coinsbee.com'
  } catch {
    return false
  }
}

function stockFromJsonLd(html: string): string {
  const flags: string[] = []
  const walk = (node: any) => {
    if (!node) return
    if (Array.isArray(node)) { node.forEach(walk); return }
    if (typeof node !== 'object') return
    const typ = node['@type']
    const types = (Array.isArray(typ) ? typ : [typ]).map((x: any) => String(x || '').toLowerCase())
    if (types.some((t: string) => t.includes('product') || t === 'offer' || t === 'aggregateoffer')) {
      const direct = stockFromAvailability(node.availability)
      if (Array.isArray(node.offers)) {
        const os = node.offers.map((o: any) => stockFromAvailability(o?.availability)).filter(Boolean)
        if (os.includes('in')) flags.push('in')
        else if (os.includes('preorder')) flags.push('preorder')
        else if (os.length && os.every((s: string) => s === 'out')) flags.push('out')
      } else if (direct) flags.push(direct)
      else if (node.offers && !Array.isArray(node.offers)) {
        const st = stockFromAvailability(node.offers.availability)
        if (st) flags.push(st)
      }
    }
    for (const k of ['@graph', 'mainEntity', 'itemListElement', 'item', 'offers']) {
      if (node[k]) walk(node[k])
    }
  }
  for (const raw of walkScripts(html, 'ld+json')) {
    try { walk(JSON.parse(raw)) } catch { /* ignore broken ld+json */ }
  }
  return combine(flags)
}

function stockFromPage(html: string, url: string): string {
  if (!html) return ''
  const flags: string[] = []
  if (coinsbeeFormVisibleOut(html)) flags.push('out')
  // CoinsBee JSON-LD availability is stale (InStock on pages whose client UI
  // shows Out of stock via a robots-disallowed API). Do not use it.
  if (!isCoinsBee(url)) {
    const ld = stockFromJsonLd(html)
    if (ld) flags.push(ld)
  }
  const meta = html.match(/property=["']product:availability["'][^>]*content=["']([^"']+)/i)
    || html.match(/content=["']([^"']+)["'][^>]*property=["']product:availability["']/i)
  if (meta) {
    const st = stockFromAvailability(meta[1])
    if (st) flags.push(st)
  }
  for (const raw of walkScripts(html, 'json')) {
    try {
      const obj = JSON.parse(raw)
      const stack = Array.isArray(obj) ? [...obj] : [obj]
      while (stack.length) {
        const node = stack.pop()
        if (!node || typeof node !== 'object') continue
        if (Array.isArray(node)) { stack.push(...node); continue }
        const st = stockFromShopifyProduct(node) || stockFromWooProduct(node) || stockFromAvailability((node as any).availability || (node as any).stock_status)
        if (st) { flags.push(st); break }
        for (const v of Object.values(node as any)) {
          if (v && typeof v === 'object') stack.push(v as any)
        }
      }
    } catch { /* ignore */ }
  }
  return combine(flags)
}

function allowedUrl(raw: string): string | null {
  if (!raw) return null
  try {
    const u = new URL(raw)
    if (u.protocol !== 'http:' && u.protocol !== 'https:') return null
    if (BLOCKED_HOSTS.has(u.hostname.toLowerCase())) return null
    return u.toString()
  } catch {
    return null
  }
}

async function fetchStock(abs: string): Promise<string> {
  const r = await fetch(abs, {
    headers: { Accept: 'text/html,application/xhtml+xml', 'User-Agent': UA },
    redirect: 'follow',
    signal: AbortSignal.timeout(TIMEOUT_MS),
    next: { revalidate: REVALIDATE },
  })
  if (!(r.status >= 200 && r.status < 300)) return ''
  const html = await r.text()
  return stockFromPage(html, abs)
}

const cachedFetch = unstable_cache(
  async (abs: string) => {
    try {
      return await fetchStock(abs)
    } catch {
      return ''
    }
  },
  ['live-gift-stock-v1'],
  { revalidate: REVALIDATE },
)

function emitGiftUrl(o: GiftOffer, raw: string): string {
  return applyAffiliate(raw || '', o.shopId, 'product')
}

async function checkOffer(o: GiftOffer): Promise<OfferStock> {
  const stored = (o.stock === 'in' || o.stock === 'out' || o.stock === 'preorder') ? o.stock : ''
  const raw = o.productUrl || ''
  const abs = allowedUrl(raw)
  const checkedAt = new Date().toISOString()
  const productUrl = emitGiftUrl(o, raw)
  if (!abs) {
    return { productUrl, shopName: o.shopName || '', stock: stored, soldOut: stored === 'out', source: 'stored', checkedAt }
  }
  const live = await cachedFetch(abs)
  if (live) {
    return { productUrl, shopName: o.shopName || '', stock: live, soldOut: live === 'out', source: 'live', checkedAt }
  }
  return { productUrl, shopName: o.shopName || '', stock: stored, soldOut: stored === 'out', source: 'stored', checkedAt }
}

export async function GET(req: NextRequest) {
  const id = (req.nextUrl.searchParams.get('id') || '').trim()
  if (!id) return NextResponse.json({ error: 'missing id' }, { status: 400 })
  const row = getGiftOffers(id)
  if (!row) return NextResponse.json({ error: 'not found' }, { status: 404 })
  const offers = await Promise.all((row.offers || []).map(checkOffer))
  return NextResponse.json({ id: row.id, offers, checkedAt: new Date().toISOString() })
}
