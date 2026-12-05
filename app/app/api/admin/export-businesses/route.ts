
import { NextRequest, NextResponse } from 'next/server'
import { getServerSession } from 'next-auth'
import { authOptions } from '@/lib/auth'
import { prisma } from '@/lib/db'

export const dynamic = 'force-dynamic'

export async function GET(request: NextRequest) {
  try {
    const session = await getServerSession(authOptions)
    
    if (!session?.user || session.user.role !== 'admin') {
      return NextResponse.json(
        { error: 'Unauthorized' },
        { status: 401 }
      )
    }

    // Query all businesses (approved and pending) with country information
    const businesses = await prisma.business.findMany({
      include: {
        country: true
      },
      orderBy: [
        { status: 'desc' }, // Show approved first, then pending
        { country: { name: 'asc' } },
        { name: 'asc' }
      ]
    })

    if (businesses.length === 0) {
      return NextResponse.json(
        { error: 'No businesses to export' },
        { status: 404 }
      )
    }

    // Generate CSV content with exact column headers matching upload format
    const csvHeaders = ['Name', 'Country', 'Lightning (Yes/No)', 'Website (optional)', 'Description (optional)', 'Category (optional)']
    
    const csvRows = businesses.map(business => {
      return [
        `"${business.name.replace(/"/g, '""')}"`, // Escape quotes in name
        `"${business.country.name.replace(/"/g, '""')}"`, // Escape quotes in country
        business.lightningAccepted ? 'Yes' : 'No',
        business.website ? `"${business.website.replace(/"/g, '""')}"` : '', // Escape quotes in website
        business.description ? `"${business.description.replace(/"/g, '""')}"` : '', // Escape quotes in description
        business.category ? `"${business.category.replace(/"/g, '""')}"` : '' // Escape quotes in category
      ].join(',')
    })

    const csvContent = [csvHeaders.join(','), ...csvRows].join('\n')

    // Generate filename with current date
    const now = new Date()
    const dateStr = now.toISOString().split('T')[0] // YYYY-MM-DD format
    const filename = `lightning-tracker-entries-${dateStr}.csv`

    // Return CSV file as download
    const response = new NextResponse(csvContent, {
      status: 200,
      headers: {
        'Content-Type': 'text/csv',
        'Content-Disposition': `attachment; filename="${filename}"`,
        'Cache-Control': 'no-cache'
      }
    })

    return response
  } catch (error) {
    console.error('Error exporting businesses:', error)
    return NextResponse.json(
      { error: 'Failed to export businesses' },
      { status: 500 }
    )
  }
}
