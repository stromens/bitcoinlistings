
import { NextRequest, NextResponse } from 'next/server'
import { requireAuth, canPerformAdminOnlyActions } from '@/lib/auth-utils'
import { prisma } from '@/lib/db'

export const dynamic = 'force-dynamic'

// GET all moderators
export async function GET(request: NextRequest) {
  try {
    const { user, error } = await requireAuth('admin')
    
    if (!user || error) {
      return NextResponse.json({ error: error || 'Unauthorized' }, { status: 401 })
    }

    if (!canPerformAdminOnlyActions(user.role)) {
      return NextResponse.json({ error: 'Admin access required' }, { status: 403 })
    }

    const moderators = await prisma.user.findMany({
      where: {
        role: 'moderator'
      },
      select: {
        id: true,
        email: true,
        name: true,
        role: true,
        createdAt: true,
        updatedAt: true,
        _count: {
          select: {
            sessions: true
          }
        }
      },
      orderBy: {
        createdAt: 'asc'
      }
    })

    return NextResponse.json({ 
      moderators: moderators.map(mod => ({
        ...mod,
        activeSessions: mod._count.sessions
      }))
    })

  } catch (error) {
    console.error('Error fetching moderators:', error)
    return NextResponse.json({ error: 'Internal server error' }, { status: 500 })
  }
}

// POST - Add new moderator
export async function POST(request: NextRequest) {
  try {
    const { user, error } = await requireAuth('admin')
    
    if (!user || error) {
      return NextResponse.json({ error: error || 'Unauthorized' }, { status: 401 })
    }

    if (!canPerformAdminOnlyActions(user.role)) {
      return NextResponse.json({ error: 'Admin access required' }, { status: 403 })
    }

    const { email } = await request.json()

    if (!email) {
      return NextResponse.json({ error: 'Email is required' }, { status: 400 })
    }

    // Find the user by email
    const targetUser = await prisma.user.findUnique({
      where: { email: email.toLowerCase() }
    })

    if (!targetUser) {
      return NextResponse.json({ error: 'User not found with that email' }, { status: 404 })
    }

    if (targetUser.role === 'admin') {
      return NextResponse.json({ error: 'Cannot change admin user to moderator' }, { status: 400 })
    }

    if (targetUser.role === 'moderator') {
      return NextResponse.json({ error: 'User is already a moderator' }, { status: 400 })
    }

    // Update user role to moderator
    const updatedUser = await prisma.user.update({
      where: { id: targetUser.id },
      data: { role: 'moderator' },
      select: {
        id: true,
        email: true,
        name: true,
        role: true,
        createdAt: true,
        updatedAt: true
      }
    })

    return NextResponse.json({ 
      success: true, 
      moderator: updatedUser,
      message: `${email} has been promoted to moderator`
    })

  } catch (error) {
    console.error('Error adding moderator:', error)
    return NextResponse.json({ error: 'Internal server error' }, { status: 500 })
  }
}
