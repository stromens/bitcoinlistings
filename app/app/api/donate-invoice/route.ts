import { createHash } from 'crypto'
import { NextResponse } from 'next/server'
import { decode } from 'light-bolt11-decoder'
import { encodeLnurl } from '@/lib/lnurl'

export const runtime = 'nodejs'
export const dynamic = 'force-dynamic'
export const revalidate = 0

// Donations are optional. Set DONATE_LIGHTNING_ADDRESS (user@domain) to enable them.
const LIGHTNING_ADDRESS = process.env.DONATE_LIGHTNING_ADDRESS || process.env.NEXT_PUBLIC_DONATE_LIGHTNING_ADDRESS || ''
const [LN_USER = '', ALLOWED_HOST = ''] = LIGHTNING_ADDRESS.split('@')
const LNURLP = LIGHTNING_ADDRESS ? `https://${ALLOWED_HOST}/.well-known/lnurlp/${LN_USER}` : ''
const LNURL = LNURLP ? encodeLnurl(LNURLP) : ''
const FETCH_MS = 15000

function addressFields() {
  return {
    lightningAddress: LIGHTNING_ADDRESS,
    lnurl: LNURL,
    lnurlUri: `lightning:${LNURL}`,
    addressUri: `lightning:${LIGHTNING_ADDRESS}`,
  }
}

type Json = Record<string, unknown>

function json(body: unknown, status = 200) {
  return NextResponse.json(body, {
    status,
    headers: {
      'Cache-Control': 'no-store, no-cache, must-revalidate',
      Pragma: 'no-cache',
    },
  })
}

function allowedBlitzUrl(raw: string, kind: 'callback' | 'verify' | 'payRequest'): URL | null {
  let u: URL
  try {
    u = new URL(raw)
  } catch {
    return null
  }
  if (u.protocol !== 'https:' || u.hostname !== ALLOWED_HOST) return null
  if (u.username || u.password || u.port) return null
  if (kind === 'payRequest' && !u.pathname.startsWith('/.well-known/lnurlp/')) return null
  if (kind === 'callback' && !u.pathname.startsWith('/.well-known/lnurlp/')) return null
  if (kind === 'verify' && !u.pathname.startsWith('/.well-known/lnurlverify/')) return null
  return u
}

async function fetchJson(url: string, kind: 'callback' | 'verify' | 'payRequest'): Promise<{ ok: boolean; status: number; data: Json | null; error?: string }> {
  try {
    const r = await fetch(url, {
      cache: 'no-store',
      headers: { Accept: 'application/json', 'User-Agent': 'BitcoinListings/1.0 (donate-invoice)' },
      redirect: 'follow',
      signal: AbortSignal.timeout(FETCH_MS),
    })
    const finalUrl = allowedBlitzUrl(r.url || url, kind)
    if (!finalUrl) {
      return { ok: false, status: r.status, data: null, error: 'Unexpected Lightning address response' }
    }
    const text = await r.text()
    let data: Json | null = null
    try {
      data = JSON.parse(text) as Json
    } catch {
      data = null
    }
    if (!data || typeof data !== 'object') {
      return { ok: false, status: r.status, data: null, error: 'Invalid response from the Lightning address' }
    }
    return { ok: r.ok, status: r.status, data }
  } catch {
    return { ok: false, status: 0, data: null, error: 'Could not reach the Lightning address' }
  }
}

/** Live USD per 1 BTC. mempool.space first, CoinGecko if that fails. Never cached. */
async function fetchUsdPerBtc(): Promise<{ usd: number; source: string } | { error: string }> {
  try {
    const r = await fetch('https://mempool.space/api/v1/prices', {
      cache: 'no-store',
      headers: { Accept: 'application/json', 'User-Agent': 'BitcoinListings/1.0 (donate-invoice)' },
      signal: AbortSignal.timeout(10000),
    })
    if (r.ok) {
      const j = await r.json() as Json
      const usd = Number(j.USD)
      if (Number.isFinite(usd) && usd > 0) return { usd, source: 'mempool.space' }
    }
  } catch { /* fall through */ }
  try {
    const r = await fetch('https://api.coingecko.com/api/v3/simple/price?ids=bitcoin&vs_currencies=usd', {
      cache: 'no-store',
      headers: { Accept: 'application/json', 'User-Agent': 'BitcoinListings/1.0 (donate-invoice)' },
      signal: AbortSignal.timeout(10000),
    })
    if (r.ok) {
      const j = await r.json() as { bitcoin?: { usd?: unknown } }
      const usd = Number(j?.bitcoin?.usd)
      if (Number.isFinite(usd) && usd > 0) return { usd, source: 'coingecko' }
    }
  } catch { /* fall through */ }
  return { error: 'Bitcoin price unavailable' }
}

function parseUsd(raw: unknown): number | null {
  let n: number
  if (typeof raw === 'number') {
    n = raw
  } else {
    const s = String(raw ?? '').trim().replace(/[$,\s]/g, '')
    if (!/^\d+(\.\d{1,2})?$/.test(s)) return null
    n = Number(s)
  }
  if (!Number.isFinite(n) || n <= 0) return null
  const cents = Math.round(n * 100)
  if (cents < 1) return null
  if (Math.abs(n * 100 - cents) > 0.001) return null
  return cents / 100
}

function usdToSats(usd: number, usdPerBtc: number): number {
  return Math.round((usd / usdPerBtc) * 100_000_000)
}

function formatUsd(n: number): string {
  return new Intl.NumberFormat('en-US', { style: 'currency', currency: 'USD' }).format(n)
}

function usdBounds(minSats: number, maxSats: number, usdPerBtc: number): { minUsd: number; maxUsd: number } {
  const minUsd = Math.max(0.01, Math.ceil((minSats / 100_000_000) * usdPerBtc * 100) / 100)
  const maxUsd = Math.floor((maxSats / 100_000_000) * usdPerBtc * 100) / 100
  return { minUsd, maxUsd }
}

type Limits = { minSats: number; maxSats: number; commentAllowed: number; minSendable: number; maxSendable: number }

function limitsFromPayRequest(pay: Json): Limits | { error: string } {
  if (pay.status === 'ERROR') {
    return { error: typeof pay.reason === 'string' && pay.reason ? pay.reason : 'Lightning address returned an error' }
  }
  if (pay.tag !== 'payRequest') {
    return { error: 'Lightning address did not return a pay request' }
  }
  const minSendable = Number(pay.minSendable)
  const maxSendable = Number(pay.maxSendable)
  if (!Number.isFinite(minSendable) || !Number.isFinite(maxSendable) || minSendable <= 0 || maxSendable < minSendable) {
    return { error: 'Lightning address sent invalid amount limits' }
  }
  return {
    minSats: Math.ceil(minSendable / 1000),
    maxSats: Math.floor(maxSendable / 1000),
    commentAllowed: Math.max(0, Math.floor(Number(pay.commentAllowed) || 0)),
    minSendable,
    maxSendable,
  }
}

async function loadPayRequest(): Promise<{ pay: Json; limits: Limits } | { error: string; status: 502 }> {
  const res = await fetchJson(LNURLP, 'payRequest')
  if (!res.ok || !res.data) {
    return { error: res.error || 'Could not load the Lightning address', status: 502 }
  }
  const limits = limitsFromPayRequest(res.data)
  if ('error' in limits) return { error: limits.error, status: 502 }
  return { pay: res.data, limits }
}

export async function GET() {
  const loaded = await loadPayRequest()
  if ('error' in loaded) {
    return json({ error: loaded.error, code: 'fetch_failed', ...addressFields() }, loaded.status)
  }
  const rate = await fetchUsdPerBtc()
  const body: Json = { minSats: loaded.limits.minSats, maxSats: loaded.limits.maxSats, commentAllowed: loaded.limits.commentAllowed, ...addressFields() }
  if (!('error' in rate)) {
    const bounds = usdBounds(loaded.limits.minSats, loaded.limits.maxSats, rate.usd)
    body.usdRate = rate.usd
    body.rateSource = rate.source
    body.minUsd = bounds.minUsd
    body.maxUsd = bounds.maxUsd
  }
  return json(body)
}

export async function POST(req: Request) {
  let body: Json = {}
  try {
    body = (await req.json()) as Json
  } catch {
    return json({ error: 'Invalid request', code: 'invalid_amount' }, 400)
  }

  if (typeof body.verify === 'string') {
    const verifyUrl = allowedBlitzUrl(body.verify, 'verify')
    if (!verifyUrl) {
      return json({ error: 'Invalid verify URL', code: 'verify_failed' }, 400)
    }
    const res = await fetchJson(verifyUrl.toString(), 'verify')
    if (!res.data) {
      return json({ error: res.error || 'Could not check payment status', code: 'verify_failed' }, 502)
    }
    if (res.data.status === 'ERROR') {
      return json({ error: typeof res.data.reason === 'string' ? res.data.reason : 'Payment check failed', code: 'verify_failed' }, 502)
    }
    return json({
      settled: res.data.settled === true,
      expired: res.data.expired === true,
    })
  }

  const rawSats = body.amountSats
  let sats: number | null = null
  if (rawSats != null && rawSats !== '') {
    const n = typeof rawSats === 'number' ? rawSats : Number(String(rawSats).trim())
    if (!Number.isInteger(n) || n < 1) {
      return json({ error: 'Enter a whole number of sats', code: 'invalid_amount' }, 400)
    }
    sats = n
  }

  let amountUsd = parseUsd(body.amountUsd)
  if (sats == null && amountUsd == null) {
    return json({ error: 'Enter a dollar amount', code: 'invalid_amount' }, 400)
  }

  const rate = await fetchUsdPerBtc()
  if ('error' in rate) {
    return json({ error: rate.error, code: 'fetch_failed' }, 502)
  }

  if (sats == null) {
    sats = usdToSats(amountUsd as number, rate.usd)
  }
  if (amountUsd == null) {
    amountUsd = Math.round((sats / 100_000_000) * rate.usd * 100) / 100
  }
  if (sats == null || amountUsd == null) {
    return json({ error: 'Enter a dollar amount', code: 'invalid_amount' }, 400)
  }

  const loaded = await loadPayRequest()
  if ('error' in loaded) {
    return json({ error: loaded.error, code: 'fetch_failed' }, loaded.status)
  }
  const { pay, limits } = loaded
  const usdRange = usdBounds(limits.minSats, limits.maxSats, rate.usd)

  const msat = sats * 1000
  if (!Number.isInteger(sats) || sats < 1 || msat < limits.minSendable || msat > limits.maxSendable) {
    return json({
      error: `Enter an amount between ${formatUsd(usdRange.minUsd)} and ${formatUsd(usdRange.maxUsd)}`,
      code: 'out_of_range',
      minSats: limits.minSats,
      maxSats: limits.maxSats,
      minUsd: usdRange.minUsd,
      maxUsd: usdRange.maxUsd,
    }, 400)
  }

  const commentAllowed = limits.commentAllowed
  let comment = typeof body.comment === 'string' ? body.comment.trim() : ''
  if (comment && commentAllowed <= 0) {
    comment = ''
  }
  if (comment.length > commentAllowed) {
    return json({ error: `Comment is limited to ${commentAllowed} characters`, code: 'comment_too_long', commentAllowed }, 400)
  }

  const callback = allowedBlitzUrl(String(pay.callback || ''), 'callback')
  if (!callback) {
    return json({ error: 'Lightning address sent an invalid callback', code: 'fetch_failed' }, 502)
  }
  callback.searchParams.set('amount', String(msat))
  if (comment) callback.searchParams.set('comment', comment)

  const invRes = await fetchJson(callback.toString(), 'callback')
  if (!invRes.data) {
    return json({ error: invRes.error || 'Could not get an invoice', code: 'fetch_failed' }, 502)
  }
  if (invRes.data.status === 'ERROR' || !invRes.ok) {
    const reason = typeof invRes.data.reason === 'string' && invRes.data.reason
      ? invRes.data.reason
      : 'Could not get an invoice'
    return json({ error: reason, code: 'fetch_failed' }, 502)
  }

  const prRaw = typeof invRes.data.pr === 'string' ? invRes.data.pr.trim() : ''
  const pr = prRaw.replace(/^lightning:/i, '')
  if (!pr || !/^ln(bc|tb|tbs|bcrt)/i.test(pr)) {
    return json({ error: 'Lightning address did not return an invoice', code: 'invalid_invoice' }, 502)
  }

  let decoded: ReturnType<typeof decode>
  try {
    decoded = decode(pr)
  } catch {
    return json({ error: 'Returned invoice could not be decoded', code: 'invalid_invoice' }, 502)
  }

  const amountSection = decoded.sections.find((s) => s.name === 'amount') as { name: string; value?: string } | undefined
  const invoiceMsat = amountSection?.value != null ? String(amountSection.value) : ''
  if (invoiceMsat !== String(msat)) {
    return json({ error: 'Invoice amount did not match the requested amount', code: 'amount_mismatch' }, 502)
  }

  const hashSection = decoded.sections.find((s) => (s as { name: string }).name === 'description_hash') as { name: string; value?: string } | undefined
  if (hashSection?.value) {
    const expected = createHash('sha256').update(String(pay.metadata ?? ''), 'utf8').digest('hex')
    if (String(hashSection.value).toLowerCase() !== expected.toLowerCase()) {
      return json({ error: 'Invoice description hash did not match', code: 'hash_mismatch' }, 502)
    }
  }

  const timestampSection = decoded.sections.find((s) => s.name === 'timestamp') as { name: string; value?: number } | undefined
  const expirySec = typeof decoded.expiry === 'number' && decoded.expiry > 0 ? decoded.expiry : 3600
  const ts = Number(timestampSection?.value)
  const expiresAt = (Number.isFinite(ts) && ts > 0 ? ts + expirySec : Math.floor(Date.now() / 1000) + expirySec) * 1000

  const verifyRaw = typeof invRes.data.verify === 'string' ? invRes.data.verify : ''
  const verify = verifyRaw ? allowedBlitzUrl(verifyRaw, 'verify')?.toString() ?? null : null

  return json({
    pr,
    amountSats: sats,
    amountUsd,
    usdRate: rate.usd,
    rateSource: rate.source,
    expiresAt,
    expirySeconds: expirySec,
    verify,
  })
}
