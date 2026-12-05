
import { NextRequest, NextResponse } from 'next/server'
import { prisma } from '@/lib/db'
import { ALL_COUNTRY_MAPPINGS } from '@/lib/country-mapping'
import { requireAuth } from '@/lib/auth-utils'

export const dynamic = 'force-dynamic'

export async function POST(request: NextRequest) {
  try {
    const data = await request.json()
    
    const { name, countryId, lightningAccepted, website, description, category, submitterEmail } = data

    if (!name || !countryId || typeof lightningAccepted !== 'boolean') {
      return NextResponse.json(
        { error: 'Missing required fields' },
        { status: 400 }
      )
    }

    let finalCountryId = countryId

    // Handle temporary country IDs (e.g., "temp-US") by creating the country if needed
    if (countryId.startsWith('temp-')) {
      const countryCode = countryId.replace('temp-', '')
      
      // Find the country in the mapping
      const countryMapping = ALL_COUNTRY_MAPPINGS.find(c => c.code === countryCode)
      
      if (!countryMapping) {
        return NextResponse.json(
          { error: 'Invalid country selected' },
          { status: 400 }
        )
      }

      // Check if country already exists in database
      let existingCountry = await prisma.country.findFirst({
        where: { 
          OR: [
            { code: countryCode },
            { name: countryMapping.name }
          ]
        }
      })

      if (!existingCountry) {
        // Create the country in the database
        existingCountry = await prisma.country.create({
          data: {
            name: countryMapping.name,
            code: countryMapping.code,
            flagUrl: countryMapping.flagUrl
          }
        })
      }

      finalCountryId = existingCountry.id
    } else {
      // Verify country exists for non-temporary IDs
      const country = await prisma.country.findUnique({
        where: { id: countryId }
      })

      if (!country) {
        return NextResponse.json(
          { error: 'Invalid country selected' },
          { status: 400 }
        )
      }
    }

    const submission = await prisma.submission.create({
      data: {
        name,
        countryId: finalCountryId,
        lightningAccepted,
        website: website || null,
        description: description || null,
        category: category || null,
        submitterEmail: submitterEmail || null,
        status: 'pending'
      },
      include: {
        country: true
      }
    })

    return NextResponse.json(submission, { status: 201 })
  } catch (error) {
    console.error('Error creating submission:', error)
    return NextResponse.json(
      { error: 'Failed to create submission' },
      { status: 500 }
    )
  }
}

export async function GET() {
  try {
    const { user, error } = await requireAuth('moderator')
    
    if (!user || error) {
      return NextResponse.json(
        { error: error || 'Unauthorized' },
        { status: 401 }
      )
    }

    const submissions = await prisma.submission.findMany({
      include: {
        country: true
      },
      orderBy: {
        createdAt: 'desc'
      }
    })

    return NextResponse.json(submissions)
  } catch (error) {
    console.error('Error fetching submissions:', error)
    return NextResponse.json(
      { error: 'Failed to fetch submissions' },
      { status: 500 }
    )
  }
}
