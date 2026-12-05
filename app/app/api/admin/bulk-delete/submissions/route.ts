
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

    const { submissionIds } = await request.json()
    
    if (!Array.isArray(submissionIds) || submissionIds.length === 0) {
      return NextResponse.json(
        { error: 'Invalid submission IDs provided' },
        { status: 400 }
      )
    }

    // Verify all submissions exist before deletion
    const existingSubmissions = await prisma.submission.findMany({
      where: { id: { in: submissionIds } },
      select: { id: true, name: true, status: true }
    })

    if (existingSubmissions.length !== submissionIds.length) {
      return NextResponse.json(
        { error: 'Some submissions not found' },
        { status: 404 }
      )
    }

    // Perform bulk deletion
    const deleteResult = await prisma.submission.deleteMany({
      where: { id: { in: submissionIds } }
    })

    return NextResponse.json({ 
      success: true, 
      deletedCount: deleteResult.count,
      deletedSubmissions: existingSubmissions.map(s => ({ name: s.name, status: s.status }))
    })
  } catch (error) {
    console.error('Error bulk deleting submissions:', error)
    return NextResponse.json(
      { error: 'Failed to delete submissions' },
      { status: 500 }
    )
  }
}
