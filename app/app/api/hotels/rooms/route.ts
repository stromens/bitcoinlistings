import { NextRequest, NextResponse } from 'next/server'
import crypto from 'crypto'
import { busyResponse, clientIp, globalOver, overLimit } from '@/lib/public-limit'
import { packagesRaw } from '@/lib/travala-mcp'
import { DATE_RE, nightsBetween, MAX_NIGHTS } from '@/lib/hotels'

export const dynamic = 'force-dynamic'
export const maxDuration = 60
const RCACHE = new Map<string, { at: number; rooms: unknown[] }>()
const NO = { 'Cache-Control': 'private, no-store' }
const PUB = { 'Cache-Control': 'public, max-age=60, s-maxage=600, stale-while-revalidate=300' }
const ROOM_RE = /^\d{1,2}(,\d{1,2}){0,5}$/

function botAuthed(req: NextRequest): boolean {
  const expected = (process.env.BOT_ADMIN_TOKEN || '').trim()
  const got = (req.headers.get('authorization') || '').replace(/^Bearer\s+/i, '').trim()
  const a = Buffer.from(got), b = Buffer.from(expected)
  return !!expected && a.length === b.length && crypto.timingSafeEqual(a, b)
}

/** Room options for one hotel: read-only search_package. Nothing is booked. */
export async function GET(req: NextRequest) {
  const bot = botAuthed(req)
  const p = req.nextUrl.searchParams
  const id = (p.get('id') || '').slice(0, 40), location = (p.get('q') || '').slice(0, 120)
  const checkIn = p.get('in') || '', checkOut = p.get('out') || ''
  const rooms = (p.get('rooms') || '2').split(';').slice(0, 4)
  const n = nightsBetween(checkIn, checkOut)
  const lat = p.get('lat') ? Number(p.get('lat')) : undefined, lng = p.get('lng') ? Number(p.get('lng')) : undefined
  if (!/^\d+$/.test(id) || !location || !DATE_RE.test(checkIn) || !DATE_RE.test(checkOut) || n < 1 || n > MAX_NIGHTS || !rooms.every(r => ROOM_RE.test(r)))
    return NextResponse.json({ ok: false, error: 'query' }, { status: 400, headers: NO })
  const ck = [id, location, checkIn, checkOut, rooms.join(';')].join('|')
  const hit = RCACHE.get(ck)
  if (hit && Date.now() - hit.at < 15 * 60 * 1000 && !(bot && p.get('raw') === '1')) return NextResponse.json({ ok: true, rooms: hit.rooms }, { headers: PUB })
  if (!bot) {
    const w = overLimit('hrooms', clientIp(req), 20, 60_000) || globalOver('hrooms', 40, 60_000)
    if (w) return busyResponse(w)
  }
  try {
    const raw = await packagesRaw(id, { location, lat, lng, checkIn, checkOut, rooms })
    if (bot && p.get('raw') === '1') return NextResponse.json({ ok: true, raw }, { headers: NO })
    const list: any[] = Array.isArray(raw?.options) ? raw.options : []
    const out = list.map((x: any) => {
      const total = Number(x.totalPriceAllRoomsUSD ?? x.totalPrice), pid = String(x.packageId || x.id || '')
      if (!pid || !Number.isFinite(total) || total <= 0) return null
      return {
        id: pid, name: String(x.roomName || x.name || x.roomType || '').slice(0, 140), meal: String(x.mealType || x.meal || x.boardType || '').slice(0, 60),
        refundable: typeof x.refundability === 'string' ? x.refundability === 'refundable' : null, usdNight: total / n, usdTotal: total,
        imgs: (Array.isArray(x.imagesUrl) ? x.imagesUrl : x.imageUrl ? [x.imageUrl] : []).filter((u: unknown) => typeof u === 'string' && u.startsWith('https://')).slice(0, 8),
        amenities: (Array.isArray(x.topAmenities) ? x.topAmenities : []).filter((u: unknown) => typeof u === 'string').slice(0, 6),
      }
    }).filter(Boolean)
    if (out.length) { if (RCACHE.size > 200) RCACHE.delete(RCACHE.keys().next().value as string); RCACHE.set(ck, { at: Date.now(), rooms: out }) }
    return NextResponse.json({ ok: true, rooms: out }, { headers: out.length ? PUB : NO })
  } catch {
    return NextResponse.json({ ok: false, error: 'unavailable' }, { status: 502, headers: NO })
  }
}
