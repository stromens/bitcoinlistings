

import { NextRequest, NextResponse } from 'next/server'
import { requireAuth } from '@/lib/auth-utils'
import { prisma } from '@/lib/db'

export const dynamic = "force-dynamic"

// PATCH /api/change-requests/[id] - Approve or deny a change request
export async function PATCH(
  request: NextRequest,
  { params }: { params: { id: string } }
) {
  try {
    // Check authentication
    const { user, error } = await requireAuth('moderator')
    
    if (!user || error) {
      return NextResponse.json(
        { error: error || 'Unauthorized' },
        { status: 401 }
      )
    }

    const { action } = await request.json()
    const { id } = params

    if (!action || !['approve', 'deny'].includes(action)) {
      return NextResponse.json(
        { error: 'Invalid action. Must be "approve" or "deny".' },
        { status: 400 }
      )
    }

    // Get the change request with related data
    const changeRequest = await prisma.changeRequest.findUnique({
      where: { id },
      include: {
        business: true,
        originalCountry: true,
        proposedCountry: true
      }
    })

    if (!changeRequest) {
      return NextResponse.json(
        { error: 'Change request not found' },
        { status: 404 }
      )
    }

    if (changeRequest.status !== 'pending') {
      return NextResponse.json(
        { error: 'Change request has already been processed' },
        { status: 400 }
      )
    }

    if (action === 'approve') {
      if (changeRequest.requestType === 'deletion') {
        // Handle deletion request - update the change request status first, then delete the business
        // This avoids foreign key constraint issues with transaction
        await prisma.changeRequest.update({
          where: { id },
          data: {
            status: 'approved',
            approvedAt: new Date(),
            approvedBy: user.id
          }
        })
        
        await prisma.business.delete({
          where: { id: changeRequest.businessId }
        })

        return NextResponse.json({
          message: 'Deletion request approved and business deleted successfully'
        })
      } else {
        // Handle change request - update the business with approved changes
        const updateData: any = {}
        
        if (changeRequest.proposedName) {
          updateData.name = changeRequest.proposedName
        }
        
        if (changeRequest.proposedCategory) {
          updateData.category = changeRequest.proposedCategory
        }
        
        if (changeRequest.proposedCountryId) {
          updateData.countryId = changeRequest.proposedCountryId
        }
        
        if (changeRequest.proposedWebsite !== null) {
          updateData.website = changeRequest.proposedWebsite
        }
        
        if (changeRequest.proposedDescription !== null) {
          updateData.description = changeRequest.proposedDescription
        }

        // Update both the business and the change request status in a transaction
        await prisma.$transaction([
          prisma.business.update({
            where: { id: changeRequest.businessId },
            data: updateData
          }),
          prisma.changeRequest.update({
            where: { id },
            data: {
              status: 'approved',
              approvedAt: new Date(),
              approvedBy: user.id
            }
          })
        ])

        return NextResponse.json({
          message: 'Change request approved and business updated successfully'
        })
      }
    } else {
      // Deny the change request
      await prisma.changeRequest.update({
        where: { id },
        data: {
          status: 'denied',
          approvedAt: new Date(),
          approvedBy: user.id
        }
      })

      return NextResponse.json({
        message: `${changeRequest.requestType === 'deletion' ? 'Deletion' : 'Change'} request denied successfully`
      })
    }
  } catch (error) {
    console.error('Error processing change request:', error)
    return NextResponse.json(
      { error: 'Internal server error' },
      { status: 500 }
    )
  }
}
