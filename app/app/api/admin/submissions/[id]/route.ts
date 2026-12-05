
import { NextRequest, NextResponse } from 'next/server'
import { requireAuth } from '@/lib/auth-utils'
import { prisma } from '@/lib/db'

export const dynamic = 'force-dynamic'

export async function PATCH(
  request: NextRequest,
  { params }: { params: { id: string } }
) {
  try {
    const { user, error } = await requireAuth('moderator')
    
    if (!user || error) {
      return NextResponse.json(
        { error: error || 'Unauthorized' },
        { status: 401 }
      )
    }

    const { action } = await request.json()
    
    if (!['approve', 'deny'].includes(action)) {
      return NextResponse.json(
        { error: 'Invalid action' },
        { status: 400 }
      )
    }

    const submission = await prisma.submission.findUnique({
      where: { id: params.id },
      include: { country: true }
    })

    if (!submission) {
      return NextResponse.json(
        { error: 'Submission not found' },
        { status: 404 }
      )
    }

    if (action === 'approve') {
      // Create business entry and update submission status
      await prisma.$transaction([
        prisma.business.create({
          data: {
            name: submission.name,
            countryId: submission.countryId,
            lightningAccepted: submission.lightningAccepted,
            website: submission.website,
            description: submission.description,
            category: submission.category,
            status: 'approved'
          }
        }),
        prisma.submission.update({
          where: { id: params.id },
          data: { status: 'approved' }
        })
      ])
    } else {
      // Just update submission status to denied
      await prisma.submission.update({
        where: { id: params.id },
        data: { status: 'denied' }
      })
    }

    return NextResponse.json({ success: true })
  } catch (error) {
    console.error('Error updating submission:', error)
    return NextResponse.json(
      { error: 'Failed to update submission' },
      { status: 500 }
    )
  }
}
