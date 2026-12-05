
import { NextRequest, NextResponse } from 'next/server'
import { getServerSession } from 'next-auth/next'
import { authOptions } from '@/lib/auth'
import { prisma } from '@/lib/db'

export const dynamic = 'force-dynamic'

export async function PATCH(request: NextRequest) {
  try {
    const session = await getServerSession(authOptions)
    
    if (!session?.user?.email) {
      return NextResponse.json({ error: 'Unauthorized' }, { status: 401 })
    }

    // Check if user is admin
    const currentUser = await prisma.user.findUnique({
      where: { email: session.user.email },
      select: { id: true, role: true }
    })

    if (!currentUser || currentUser.role !== 'admin') {
      return NextResponse.json({ error: 'Admin access required' }, { status: 403 })
    }

    const { email } = await request.json()
    const newEmail = email

    if (!newEmail || typeof newEmail !== 'string') {
      return NextResponse.json({ error: 'Valid email address is required' }, { status: 400 })
    }

    // Email validation
    const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/
    if (!emailRegex.test(newEmail)) {
      return NextResponse.json({ error: 'Please enter a valid email address' }, { status: 400 })
    }

    // Check if email already exists (but allow updating to the same email)
    const existingUser = await prisma.user.findUnique({
      where: { email: newEmail }
    })

    if (existingUser && existingUser.id !== currentUser.id) {
      return NextResponse.json({ error: 'Email already in use by another user' }, { status: 400 })
    }

    // Update the user's email
    const updatedUser = await prisma.user.update({
      where: { id: currentUser.id },
      data: { 
        email: newEmail,
        updatedAt: new Date()
      },
      select: {
        email: true,
        updatedAt: true
      }
    })

    return NextResponse.json({ 
      success: true,
      email: updatedUser.email,
      lastUpdated: updatedUser.updatedAt.toISOString()
    })

  } catch (error) {
    console.error('Error updating email:', error)
    return NextResponse.json(
      { error: 'Internal server error' },
      { status: 500 }
    )
  }
}
