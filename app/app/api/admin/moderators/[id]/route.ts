
import { NextRequest, NextResponse } from 'next/server'
import { requireAuth, canPerformAdminOnlyActions } from '@/lib/auth-utils'
import { prisma } from '@/lib/db'

export const dynamic = 'force-dynamic'

// DELETE - Remove moderator (demote to user)
export async function DELETE(
  request: NextRequest,
  { params }: { params: { id: string } }
) {
  try {
    const { user, error } = await requireAuth('admin')
    
    if (!user || error) {
      return NextResponse.json({ error: error || 'Unauthorized' }, { status: 401 })
    }

    if (!canPerformAdminOnlyActions(user.role)) {
      return NextResponse.json({ error: 'Admin access required' }, { status: 403 })
    }

    const moderatorId = params.id

    if (!moderatorId) {
      return NextResponse.json({ error: 'Moderator ID is required' }, { status: 400 })
    }

    // Find the moderator
    const moderator = await prisma.user.findUnique({
      where: { id: moderatorId }
    })

    if (!moderator) {
      return NextResponse.json({ error: 'Moderator not found' }, { status: 404 })
    }

    if (moderator.role !== 'moderator') {
      return NextResponse.json({ error: 'User is not a moderator' }, { status: 400 })
    }

    // Demote moderator to regular user
    const updatedUser = await prisma.user.update({
      where: { id: moderatorId },
      data: { role: 'user' },
      select: {
        id: true,
        email: true,
        name: true,
        role: true
      }
    })

    return NextResponse.json({ 
      success: true, 
      user: updatedUser,
      message: `${moderator.email} has been demoted from moderator to user`
    })

  } catch (error) {
    console.error('Error removing moderator:', error)
    return NextResponse.json({ error: 'Internal server error' }, { status: 500 })
  }
}
