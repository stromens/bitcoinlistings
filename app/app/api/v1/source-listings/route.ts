import { NextResponse } from 'next/server'
import { prisma } from '@/lib/db'

export const dynamic = 'force-dynamic'
export const revalidate = 0

// Read-only feed of the approved listings straight from the live database (same shape as the
// original /api/businesses). tools/reindex.py reads this so admin-approved shops keep flowing
// into the search index after the new site went live. Public data only; no writes.
export async function GET() {
  try {
    const [businesses, countries] = await Promise.all([
      prisma.business.findMany({
        where: { status: 'approved' },
        select: {
          id: true, name: true, countryId: true, lightningAccepted: true, website: true,
          description: true, category: true, status: true, createdAt: true,
          country: { select: { id: true, name: true, code: true, flagUrl: true } },
        },
        orderBy: { name: 'asc' },
      }),
      prisma.country.findMany({ select: { id: true, name: true, code: true, flagUrl: true }, orderBy: { name: 'asc' } }),
    ])
    return NextResponse.json(
      { businesses, countries, pagination: { page: 1, limit: businesses.length, totalCount: businesses.length, totalPages: 1, hasMore: false } },
      { headers: { 'Cache-Control': 'no-store' } },
    )
  } catch {
    return NextResponse.json({ error: 'listing source unavailable' }, { status: 503 })
  }
}
