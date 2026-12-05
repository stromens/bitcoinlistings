
import { NextRequest, NextResponse } from 'next/server'
import { getServerSession } from 'next-auth'
import { authOptions } from '@/lib/auth'
import { prisma } from '@/lib/db'

export const dynamic = 'force-dynamic'

export async function POST(request: NextRequest) {
  try {
    const session = await getServerSession(authOptions)
    
    if (!session?.user || session.user.role !== 'admin') {
      return NextResponse.json(
        { error: 'Unauthorized' },
        { status: 401 }
      )
    }

    const { businessIds } = await request.json()
    
    if (!Array.isArray(businessIds) || businessIds.length === 0) {
      return NextResponse.json(
        { error: 'Invalid business IDs provided' },
        { status: 400 }
      )
    }

    // Verify all businesses exist before deletion
    const existingBusinesses = await prisma.business.findMany({
      where: { id: { in: businessIds } },
      select: { id: true, name: true }
    })

    if (existingBusinesses.length !== businessIds.length) {
      return NextResponse.json(
        { error: 'Some businesses not found' },
        { status: 404 }
      )
    }

    // Perform bulk deletion
    const deleteResult = await prisma.business.deleteMany({
      where: { id: { in: businessIds } }
    })

    return NextResponse.json({ 
      success: true, 
      deletedCount: deleteResult.count,
      deletedBusinesses: existingBusinesses.map(b => b.name)
    })
  } catch (error) {
    console.error('Error bulk deleting businesses:', error)
    return NextResponse.json(
      { error: 'Failed to delete businesses' },
      { status: 500 }
    )
  }
}
