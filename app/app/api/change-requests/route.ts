
import { NextRequest, NextResponse } from 'next/server'
import { PrismaClient } from '@prisma/client'
import { requireAuth } from '@/lib/auth-utils'

const prisma = new PrismaClient()

export const dynamic = "force-dynamic"

// POST /api/change-requests - Create a new change request
export async function POST(request: NextRequest) {
  try {
    const body = await request.json()
    const {
      businessId,
      reason,
      requestType = 'change',
      proposedName,
      proposedCountryId,
      proposedLightningAccepted,
      proposedWebsite,
      proposedDescription,
      proposedCategory
    } = body

    // Validate required fields
    if (!businessId || !reason) {
      return NextResponse.json(
        { error: 'Business ID and reason are required' },
        { status: 400 }
      )
    }

    // Validate request type
    if (!['change', 'deletion'].includes(requestType)) {
      return NextResponse.json(
        { error: 'Invalid request type' },
        { status: 400 }
      )
    }

    // Get the original business data
    const business = await prisma.business.findUnique({
      where: { id: businessId },
      include: { country: true }
    })

    if (!business) {
      return NextResponse.json(
        { error: 'Business not found' },
        { status: 404 }
      )
    }

    // Create the change request - for deletion requests, we don't store proposed changes
    const changeRequestData = {
      businessId,
      reason,
      requestType,
      // Store original data
      originalName: business.name,
      originalCountryId: business.countryId,
      originalLightningAccepted: business.lightningAccepted,
      originalWebsite: business.website,
      originalDescription: business.description,
      originalCategory: business.category,
    }

    // Only add proposed changes for change requests (not deletion requests)
    if (requestType === 'change') {
      Object.assign(changeRequestData, {
        // Store proposed changes (only if different from original)
        proposedName: proposedName !== business.name ? proposedName : null,
        proposedCountryId: proposedCountryId !== business.countryId ? proposedCountryId : null,
        proposedLightningAccepted: proposedLightningAccepted !== business.lightningAccepted ? proposedLightningAccepted : null,
        proposedWebsite: proposedWebsite !== business.website ? proposedWebsite : null,
        proposedDescription: proposedDescription !== business.description ? proposedDescription : null,
        proposedCategory: proposedCategory !== business.category ? proposedCategory : null
      })
    }

    const changeRequest = await prisma.changeRequest.create({
      data: changeRequestData
    })

    return NextResponse.json({ 
      message: requestType === 'deletion' ? 'Deletion request submitted successfully' : 'Change request submitted successfully',
      id: changeRequest.id 
    }, { status: 201 })
  } catch (error) {
    console.error('Error creating change request:', error)
    return NextResponse.json({ error: 'Internal server error' }, { status: 500 })
  } finally {
    await prisma.$disconnect()
  }
}

// GET /api/change-requests - Get pending change requests (for admin)
export async function GET() {
  try {
    const { user, error } = await requireAuth('moderator')
    
    if (!user || error) {
      return NextResponse.json(
        { error: error || 'Unauthorized' },
        { status: 401 }
      )
    }

    const changeRequests = await prisma.changeRequest.findMany({
      where: {
        status: 'pending'
      },
      include: {
        business: {
          include: {
            country: true
          }
        },
        originalCountry: true,
        proposedCountry: true
      },
      orderBy: {
        createdAt: 'desc'
      }
    })

    return NextResponse.json(changeRequests)
  } catch (error) {
    console.error('Error fetching change requests:', error)
    return NextResponse.json({ error: 'Internal server error' }, { status: 500 })
  } finally {
    await prisma.$disconnect()
  }
}
