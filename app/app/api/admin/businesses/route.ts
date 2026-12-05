

import { NextRequest, NextResponse } from 'next/server'
import { requireAuth } from '@/lib/auth-utils'
import { prisma } from '@/lib/db'

export const dynamic = 'force-dynamic'

export async function GET(request: NextRequest) {
  try {
    const { user, error } = await requireAuth('moderator')
    
    if (!user || error) {
      return NextResponse.json(
        { error: error || 'Unauthorized' },
        { status: 401 }
      )
    }

    // Get all businesses for admin (no pagination)
    const businesses = await prisma.business.findMany({
      select: {
        id: true,
        name: true,
        countryId: true,
        lightningAccepted: true,
        website: true,
        description: true,
        category: true,
        status: true,
        createdAt: true,
        country: {
          select: {
            id: true,
            name: true,
            code: true,
            flagUrl: true
          }
        }
      },
      orderBy: { createdAt: 'desc' }
    })

    // Get counts by status
    const approvedCount = businesses.filter(b => b.status === 'approved').length
    const pendingCount = businesses.filter(b => b.status === 'pending').length
    const totalCount = businesses.length

    return NextResponse.json({
      businesses,
      counts: {
        total: totalCount,
        approved: approvedCount,
        pending: pendingCount
      }
    })
  } catch (error) {
    console.error('Error fetching admin businesses:', error)
    return NextResponse.json(
      { error: 'Failed to fetch businesses' },
      { status: 500 }
    )
  }
}
