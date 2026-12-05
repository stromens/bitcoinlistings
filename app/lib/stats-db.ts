/** First-party site stats: one small table (site_events) in the existing DB.
 * Privacy: no IPs, no cookies. visitor = sha256(secret + Stockholm day + ip + user agent), first 16 hex chars;
 * the hash changes every day, so visitors can't be followed across days. Bots are skipped.
 */
import crypto from 'crypto'
import { prisma } from '@/lib/db'
import cfg from '@/data/stats_config.json'

export const TRACKING_ON = (cfg as any).tracking !== false

const BOT_RE = /bot|crawl|spider|slurp|scrap|headless|lighthouse|pagespeed|preview|facebookexternalhit|embedly|whatsapp|telegram|discord|slack|curl|wget|python|httpx|aiohttp|axios|node-fetch|undici|go-http|java\/|okhttp|libwww|phantom|puppeteer|playwright|selenium|vercel|uptime|monitor|pingdom|statuscake|ahrefs|semrush|mj12|dataforseo|bytespider|gptbot|claude|perplexity|ccbot|archive/i

export function isBotUA(ua: string): boolean {
  if (!ua || ua.length < 20) return true
  return BOT_RE.test(ua)
}

export function stockholmDay(d = new Date()): string {
  return new Intl.DateTimeFormat('sv-SE', { timeZone: 'Europe/Stockholm', year: 'numeric', month: '2-digit', day: '2-digit' }).format(d)
}

export function visitorHash(ip: string, ua: string): string {
  const secret = process.env.NEXTAUTH_SECRET || 'bls'
  return crypto.createHash('sha256').update(`${secret}|${stockholmDay()}|${ip}|${ua}`).digest('hex').slice(0, 16)
}

let ensured: Promise<void> | null = null
export function ensureStatsTable(): Promise<void> {
  if (!ensured) {
    ensured = (async () => {
      await prisma.$executeRawUnsafe(`CREATE TABLE IF NOT EXISTS site_events (
        id BIGSERIAL PRIMARY KEY,
        ts TIMESTAMPTZ(6) NOT NULL DEFAULT now(),
        kind TEXT NOT NULL,
        visitor TEXT,
        path TEXT,
        ref TEXT,
        country TEXT,
        q TEXT,
        n INTEGER,
        shop TEXT,
        product TEXT,
        url TEXT,
        aff BOOLEAN
      )`)
      await prisma.$executeRawUnsafe(`CREATE INDEX IF NOT EXISTS site_events_kind_ts_idx ON site_events (kind, ts)`)
    })().catch(e => { ensured = null; throw e })
  }
  return ensured
}

export type StatEvent = {
  kind: 'pv' | 'search' | 'click'
  visitor: string
  path?: string | null
  ref?: string | null
  country?: string | null
  q?: string | null
  n?: number | null
  shop?: string | null
  product?: string | null
  url?: string | null
  aff?: boolean | null
}

export async function insertEvents(evs: StatEvent[]): Promise<void> {
  if (!evs.length) return
  await ensureStatsTable()
  const cols = ['kind', 'visitor', 'path', 'ref', 'country', 'q', 'n', 'shop', 'product', 'url', 'aff']
  const params: unknown[] = []
  const rows = evs.map(e => {
    const vals = [e.kind, e.visitor, e.path ?? null, e.ref ?? null, e.country ?? null, e.q ?? null, e.n ?? null, e.shop ?? null, e.product ?? null, e.url ?? null, e.aff ?? null]
    const ph = vals.map(v => { params.push(v); return `$${params.length}` })
    return `(${ph.join(',')})`
  })
  await prisma.$executeRawUnsafe(`INSERT INTO site_events (${cols.join(',')}) VALUES ${rows.join(',')}`, ...params)
}
