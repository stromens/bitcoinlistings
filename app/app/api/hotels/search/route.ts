import { NextRequest, NextResponse } from 'next/server'
import crypto from 'crypto'
import { busyResponse, clientIp, globalOver, overLimit } from '@/lib/public-limit'
import { fetchPriceRates } from '@/lib/price-rates'
import { GROUPS, searchGroup, TravalaAuthError } from '@/lib/travala-mcp'
import { DATE_RE, MAX_NIGHTS, nightsBetween, type HotelSearchResponse } from '@/lib/hotels'

export const dynamic = 'force-dynamic'
export const maxDuration = 60

const NO = { 'Cache-Control': 'private, no-store' }
const ROOM_RE = /^\d{1,2}(,\d{1,2}){0,5}$/

/** The box checks the live API with the existing BOT_ADMIN_TOKEN (same secret as the seed route). */
function botAuthed(req: NextRequest): boolean {
  const expected = (process.env.BOT_ADMIN_TOKEN || '').trim()
  const got = (req.headers.get('authorization') || '').replace(/^Bearer\s+/i, '').trim()
  const a = Buffer.from(got), b = Buffer.from(expected)
  return !!expected && a.length === b.length && crypto.timingSafeEqual(a, b)
}

export async function GET(req: NextRequest) {
  const bot = botAuthed(req)
  const p = req.nextUrl.searchParams
  const location = (p.get('q') || '').trim().slice(0, 120)
  const checkIn = p.get('in') || '', checkOut = p.get('out') || ''
  const nights = nightsBetween(checkIn, checkOut)
  const rooms = (p.get('rooms') || '2').split(';').slice(0, 4)
  const group = Number(p.get('g') || 0)
  const lat = p.get('lat') ? Number(p.get('lat')) : undefined, lng = p.get('lng') ? Number(p.get('lng')) : undefined
  const bad = (error: string) => NextResponse.json({ ok: false, error, hotels: [], nights } satisfies HotelSearchResponse, { status: 400, headers: NO })
  if (!location || !DATE_RE.test(checkIn) || !DATE_RE.test(checkOut)) return bad('query')
  if (nights < 1 || nights > MAX_NIGHTS) return bad('dates')
  if (checkIn < new Date(Date.now() - 86400000).toISOString().slice(0, 10)) return bad('dates')
  if (!rooms.every(r => ROOM_RE.test(r))) return bad('rooms')
  if (!Number.isInteger(group) || group < 0 || group >= GROUPS.length) return bad('group')
  if ((lat != null && !(Math.abs(lat) <= 90)) || (lng != null && !(Math.abs(lng) <= 180))) return bad('coords')
  if (!bot) {
    // public: per-IP and per-instance caps keep Travala's 60 requests/min token limit safe (CDN + 15 min cache absorb repeats)
    const w = overLimit('hsearch', clientIp(req), 30, 60_000) || globalOver('hsearch', 60, 60_000)
    if (w) return busyResponse(w, { hotels: [], nights })
  }
  try {
    const [res, pr] = await Promise.all([searchGroup({ location, lat, lng, checkIn, checkOut, nights, rooms }, group), fetchPriceRates()])
    const hotels = res.hotels
    const rates = pr ? { ...pr.rates, USD: pr.usd } : undefined
    return NextResponse.json({ ok: true, hotels, nights, rates, group, groups: GROUPS.length, partial: !res.complete } satisfies HotelSearchResponse, { headers: !res.complete || !res.hotels.length ? NO : { 'Cache-Control': 'public, max-age=60, s-maxage=600, stale-while-revalidate=300' } })
  } catch (e) {
    const auth = e instanceof TravalaAuthError
    return NextResponse.json({ ok: false, error: auth ? 'auth' : 'unavailable', hotels: [], nights } satisfies HotelSearchResponse, { status: 502, headers: NO })
  }
}
