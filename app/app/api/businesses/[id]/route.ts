

import { NextRequest, NextResponse } from 'next/server'
import { getServerSession } from 'next-auth'
import { authOptions } from '@/lib/auth'
import { prisma } from '@/lib/db'

export const dynamic = 'force-dynamic'

export async function DELETE(
  request: NextRequest,
  { params }: { params: { id: string } }
) {
  try {
    const session = await getServerSession(authOptions)
    
    if (!session?.user || session.user.role !== 'admin') {
      return NextResponse.json(
        { error: 'Unauthorized' },
        { status: 401 }
      )
    }

    const business = await prisma.business.findUnique({
      where: { id: params.id }
    })

    if (!business) {
      return NextResponse.json(
        { error: 'Business not found' },
        { status: 404 }
      )
    }

    await prisma.business.delete({
      where: { id: params.id }
    })

    return NextResponse.json({ success: true })
  } catch (error) {
    console.error('Error deleting business:', error)
    return NextResponse.json(
      { error: 'Failed to delete business' },
      { status: 500 }
    )
  }
}

export async function PUT(
  request: NextRequest,
  { params }: { params: { id: string } }
) {
  try {
    const session = await getServerSession(authOptions)
    
    if (!session?.user || session.user.role !== 'admin') {
      return NextResponse.json(
        { error: 'Unauthorized' },
        { status: 401 }
      )
    }

    const body = await request.json()
    const { name, countryId, lightningAccepted, website, description, category } = body

    // Validate required fields
    if (!name || !countryId || typeof lightningAccepted !== 'boolean') {
      return NextResponse.json(
        { error: 'Missing required fields: name, countryId, and lightningAccepted are required' },
        { status: 400 }
      )
    }

    // Check if business exists
    const existingBusiness = await prisma.business.findUnique({
      where: { id: params.id }
    })

    if (!existingBusiness) {
      return NextResponse.json(
        { error: 'Business not found' },
        { status: 404 }
      )
    }

    // Check if country exists
    const country = await prisma.country.findUnique({
      where: { id: countryId }
    })

    if (!country) {
      return NextResponse.json(
        { error: 'Country not found' },
        { status: 400 }
      )
    }

    // Validate description length if provided
    if (description && description.length > 300) {
      return NextResponse.json(
        { error: 'Description cannot exceed 300 characters' },
        { status: 400 }
      )
    }

    // Update the business
    const updatedBusiness = await prisma.business.update({
      where: { id: params.id },
      data: {
        name: name.trim(),
        countryId,
        lightningAccepted,
        website: website?.trim() || null,
        description: description?.trim() || null,
        category: category?.trim() || null
      },
      include: {
        country: true
      }
    })

    return NextResponse.json(updatedBusiness)
  } catch (error) {
    console.error('Error updating business:', error)
    return NextResponse.json(
      { error: 'Failed to update business' },
      { status: 500 }
    )
  }
}
