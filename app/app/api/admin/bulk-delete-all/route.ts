
import { NextRequest, NextResponse } from 'next/server'
import { requireAuth, canPerformAdminOnlyActions } from '@/lib/auth-utils'
import { prisma } from '@/lib/db'

export const dynamic = 'force-dynamic'

export async function DELETE(request: NextRequest) {
  try {
    const { user, error } = await requireAuth('admin')
    
    if (!user || error) {
      return NextResponse.json(
        { error: error || 'Unauthorized' },
        { status: 401 }
      )
    }

    if (!canPerformAdminOnlyActions(user.role)) {
      return NextResponse.json(
        { error: 'Admin access required for bulk delete operations' },
        { status: 403 }
      )
    }

    // Get counts before deletion for response
    const businessCount = await prisma.business.count()
    const submissionCount = await prisma.submission.count()
    const changeRequestCount = await prisma.changeRequest.count()
    const totalCount = businessCount + submissionCount + changeRequestCount

    if (totalCount === 0) {
      return NextResponse.json({
        success: true,
        deletedBusinesses: 0,
        deletedSubmissions: 0,
        deletedChangeRequests: 0,
        totalDeleted: 0,
        message: 'No data to delete. Database is already empty.'
      })
    }

    // Delete all data in the correct order (considering foreign key constraints)
    const [changeRequestDeleteResult, submissionDeleteResult, businessDeleteResult] = await Promise.all([
      prisma.changeRequest.deleteMany({}),
      prisma.submission.deleteMany({}),
      prisma.business.deleteMany({})
    ])

    const totalDeleted = businessDeleteResult.count + submissionDeleteResult.count + changeRequestDeleteResult.count

    return NextResponse.json({ 
      success: true, 
      deletedBusinesses: businessDeleteResult.count,
      deletedSubmissions: submissionDeleteResult.count,
      deletedChangeRequests: changeRequestDeleteResult.count,
      totalDeleted: totalDeleted,
      message: `Successfully deleted ${totalDeleted} total records: ${businessDeleteResult.count} businesses, ${submissionDeleteResult.count} submissions, and ${changeRequestDeleteResult.count} change requests.`
    })
  } catch (error) {
    console.error('Error bulk deleting all data:', error)
    return NextResponse.json(
      { error: 'Failed to delete all data' },
      { status: 500 }
    )
  }
}

// Keep POST for backwards compatibility
export async function POST(request: NextRequest) {
  return DELETE(request)
}
