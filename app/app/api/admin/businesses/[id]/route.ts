

import { NextRequest, NextResponse } from 'next/server'
import { requireAuth } from '@/lib/auth-utils'
import { prisma } from '@/lib/db'

export const dynamic = 'force-dynamic'

// PATCH /api/admin/businesses/[id] - Update a business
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

    const businessId = params.id
    const body = await request.json()
    const {
      name,
      category,
      countryId,
      website,
      description,
      lightningAccepted
    } = body

    // Validate required fields
    if (!name || !countryId) {
      return NextResponse.json(
        { error: 'Name and country are required' },
        { status: 400 }
      )
    }

    // Check if business exists
    const existingBusiness = await prisma.business.findUnique({
      where: { id: businessId }
    })

    if (!existingBusiness) {
      return NextResponse.json(
        { error: 'Business not found' },
        { status: 404 }
      )
    }

    // Check if country exists
    const countryExists = await prisma.country.findUnique({
      where: { id: countryId }
    })

    if (!countryExists) {
      return NextResponse.json(
        { error: 'Invalid country' },
        { status: 400 }
      )
    }

    // Update the business
    const updatedBusiness = await prisma.business.update({
      where: { id: businessId },
      data: {
        name: name.trim(),
        category: category || null,
        countryId,
        website: website?.trim() || null,
        description: description?.trim() || null,
        lightningAccepted: Boolean(lightningAccepted),
        updatedAt: new Date()
      },
      include: {
        country: {
          select: {
            id: true,
            name: true,
            code: true,
            flagUrl: true
          }
        }
      }
    })

    return NextResponse.json({
      message: 'Business updated successfully',
      business: updatedBusiness
    })
  } catch (error) {
    console.error('Error updating business:', error)
    return NextResponse.json(
      { error: 'Failed to update business' },
      { status: 500 }
    )
  }
}

// DELETE /api/admin/businesses/[id] - Delete a business
export async function DELETE(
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

    const businessId = params.id

    // Check if business exists
    const existingBusiness = await prisma.business.findUnique({
      where: { id: businessId }
    })

    if (!existingBusiness) {
      return NextResponse.json(
        { error: 'Business not found' },
        { status: 404 }
      )
    }

    // Delete the business (this will cascade delete related change requests)
    await prisma.business.delete({
      where: { id: businessId }
    })

    return NextResponse.json({
      message: 'Business deleted successfully'
    })
  } catch (error) {
    console.error('Error deleting business:', error)
    return NextResponse.json(
      { error: 'Failed to delete business' },
      { status: 500 }
    )
  }
}
