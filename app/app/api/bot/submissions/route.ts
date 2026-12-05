import { createHash, timingSafeEqual } from 'crypto'
import { NextRequest, NextResponse } from 'next/server'
import { prisma } from '@/lib/db'

export const runtime = 'nodejs'
export const dynamic = 'force-dynamic'
export const revalidate = 0

const WINDOW_MS = 60_000
const MAX_HITS = 30
const hits = new Map<string, number[]>()

const PUBLIC_SELECT = {
  id: true,
  name: true,
  website: true,
  category: true,
  lightningAccepted: true,
  description: true,
  createdAt: true,
  status: true,
  country: { select: { id: true, name: true, code: true, flagUrl: true } },
} as const

function json(body: unknown, status = 200) {
  return NextResponse.json(body, {
    status,
    headers: {
      'Cache-Control': 'no-store, no-cache, must-revalidate',
      Pragma: 'no-cache',
    },
  })
}

function clientIp(req: NextRequest): string {
  const fwd = req.headers.get('x-forwarded-for') || ''
  const first = fwd.split(',')[0].trim()
  return first || req.headers.get('x-real-ip') || 'unknown'
}

function rateLimited(ip: string): boolean {
  const now = Date.now()
  const arr = (hits.get(ip) || []).filter((t) => now - t < WINDOW_MS)
  arr.push(now)
  hits.set(ip, arr)
  return arr.length > MAX_HITS
}

function authorized(req: NextRequest): boolean {
  const expected = (process.env.BOT_ADMIN_TOKEN || '').trim()
  if (expected.length < 16) return false
  const header = req.headers.get('authorization') || ''
  const m = header.match(/^Bearer\s+(.+)$/i)
  const provided = (m ? m[1] : '').trim()
  if (!provided) {
    createHash('sha256').update(expected, 'utf8').digest()
    return false
  }
  const a = createHash('sha256').update(provided, 'utf8').digest()
  const b = createHash('sha256').update(expected, 'utf8').digest()
  return timingSafeEqual(a, b)
}

async function guard(req: NextRequest): Promise<NextResponse | null> {
  if (rateLimited(clientIp(req))) {
    return json({ error: 'Too many requests' }, 429)
  }
  if (!authorized(req)) {
    return json({ error: 'Unauthorized' }, 401)
  }
  return null
}

function publicRow(row: {
  id: string
  name: string
  website: string | null
  category: string | null
  lightningAccepted: boolean
  description: string | null
  createdAt: Date
  status: string
  country: { id: string; name: string; code: string; flagUrl: string } | null
}) {
  return {
    id: row.id,
    name: row.name,
    website: row.website,
    country: row.country,
    category: row.category,
    lightningAccepted: row.lightningAccepted,
    description: row.description,
    createdAt: row.createdAt,
    status: row.status,
  }
}

export async function GET(req: NextRequest) {
  const blocked = await guard(req)
  if (blocked) return blocked
  try {
    const id = req.nextUrl.searchParams.get('id')?.trim()
    if (id) {
      const row = await prisma.submission.findUnique({
        where: { id },
        select: PUBLIC_SELECT,
      })
      if (!row) return json({ error: 'Submission not found' }, 404)
      return json(publicRow(row))
    }
    const status = (req.nextUrl.searchParams.get('status') || 'pending').trim()
    if (!['pending', 'approved', 'denied'].includes(status)) {
      return json({ error: 'Invalid status' }, 400)
    }
    const rows = await prisma.submission.findMany({
      where: { status },
      select: PUBLIC_SELECT,
      orderBy: { createdAt: 'desc' },
    })
    return json({ status, count: rows.length, submissions: rows.map(publicRow) })
  } catch {
    console.error('bot submissions GET failed')
    return json({ error: 'Failed to list submissions' }, 500)
  }
}

export async function PATCH(req: NextRequest) {
  const blocked = await guard(req)
  if (blocked) return blocked
  try {
    const body = await req.json().catch(() => null)
    const id = typeof body?.id === 'string' ? body.id.trim() : ''
    const status = typeof body?.status === 'string' ? body.status.trim() : ''
    if (!id) return json({ error: 'Missing id' }, 400)
    if (!['approved', 'denied'].includes(status)) {
      return json({ error: 'Invalid status' }, 400)
    }
    const existing = await prisma.submission.findUnique({
      where: { id },
      select: { id: true },
    })
    if (!existing) return json({ error: 'Submission not found' }, 404)
    // Status only. Listings are added through add_shops.py, not a businesses insert.
    const row = await prisma.submission.update({
      where: { id },
      data: { status },
      select: PUBLIC_SELECT,
    })
    return json({ success: true, submission: publicRow(row) })
  } catch {
    console.error('bot submissions PATCH failed')
    return json({ error: 'Failed to update submission' }, 500)
  }
}
