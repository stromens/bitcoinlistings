import { NextRequest, NextResponse } from 'next/server'
import crypto from 'crypto'
import { saveState, type TravalaState } from '@/lib/travala-mcp'

export const dynamic = 'force-dynamic'

/** The box seeds (or re-seeds) the read-only Travala grant here. Authenticated with the existing BOT_ADMIN_TOKEN. */
export async function POST(req: NextRequest) {
  const expected = (process.env.BOT_ADMIN_TOKEN || '').trim()
  const got = (req.headers.get('authorization') || '').replace(/^Bearer\s+/i, '').trim()
  const a = Buffer.from(got), b = Buffer.from(expected)
  if (!expected || a.length !== b.length || !crypto.timingSafeEqual(a, b)) return new NextResponse('Not found', { status: 404 })
  let s: Partial<TravalaState> = {}
  try { s = await req.json() } catch { /* below */ }
  if (!s.client_id || !s.client_secret || !s.access_token || !s.refresh_token || !Number.isFinite(s.expires_at)) return NextResponse.json({ ok: false }, { status: 400 })
  await saveState(s as TravalaState)
  return NextResponse.json({ ok: true })
}
