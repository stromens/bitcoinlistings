
import { NextRequest, NextResponse } from 'next/server'
import { prisma } from '@/lib/db'

export const dynamic = 'force-dynamic'

// Cache for 5 minutes to improve performance
const CACHE_DURATION = 300

export async function GET(request: NextRequest) {
  try {
    // Get all approved businesses with their country information
    const businesses = await prisma.business.findMany({
      where: {
        status: 'approved'
      },
      select: {
        id: true,
        name: true,
        lightningAccepted: true,
        website: true,
        description: true,
        category: true,
        createdAt: true,
        updatedAt: true,
        country: {
          select: {
            name: true,
            code: true,
            flagUrl: true
          }
        }
      },
      orderBy: {
        name: 'asc'
      }
    })

    // Transform data into the standardized format
    // Business names as keys, details as values
    const businessData: Record<string, any> = {}
    
    businesses.forEach((business) => {
      // Create a unique key using business name and country code to handle duplicates
      const businessKey = business.country.code 
        ? `${business.name.toLowerCase().replace(/\s+/g, '_')}_${business.country.code.toLowerCase()}`
        : business.name.toLowerCase().replace(/\s+/g, '_')

      businessData[businessKey] = {
        name: business.name,
        description: business.description || '',
        category: business.category || 'Other',
        website: business.website || '',
        country: {
          name: business.country.name,
          code: business.country.code,
          flag_url: business.country.flagUrl
        },
        payment_methods: {
          lightning: business.lightningAccepted,
          // Future payment methods can be added here
          bitcoin_onchain: false, // Placeholder for future implementation
          traditional: true // Assumption that most businesses accept traditional payments
        },
        verification_status: 'approved',
        listing_metadata: {
          id: business.id,
          created_at: business.createdAt.toISOString(),
          last_updated: business.updatedAt.toISOString(),
          source: 'BitcoinListings.org'
        }
      }
    })

    // Create the standardized response format
    const response = {
      version: '1.0',
      generated_at: new Date().toISOString(),
      source: {
        name: 'BitcoinListings.org',
        description: 'Directory of businesses accepting Bitcoin Lightning payments',
        website: 'https://bitcoinlistings.org',
        api_version: '1.0'
      },
      statistics: {
        total_businesses: businesses.length,
        lightning_accepting: businesses.filter(b => b.lightningAccepted).length,
        countries_represented: new Set(businesses.map(b => b.country.code)).size,
        categories: Array.from(new Set(businesses.map(b => b.category || 'Other')))
      },
      businesses: businessData
    }

    // Set appropriate headers for caching and content type
    const headers = new Headers({
      'Content-Type': 'application/json',
      'Cache-Control': `public, max-age=${CACHE_DURATION}, s-maxage=${CACHE_DURATION}`,
      'Access-Control-Allow-Origin': '*',
      'Access-Control-Allow-Methods': 'GET',
      'Access-Control-Allow-Headers': 'Content-Type',
      'Last-Modified': new Date().toUTCString(),
      'ETag': `"${Date.now()}"` // Simple ETag based on generation time
    })

    return new NextResponse(JSON.stringify(response, null, 2), {
      status: 200,
      headers
    })

  } catch (error) {
    console.error('Error generating .well-known/business.json:', error)
    
    // Return error in standardized format
    const errorResponse = {
      version: '1.0',
      generated_at: new Date().toISOString(),
      source: {
        name: 'BitcoinListings.org',
        description: 'Directory of businesses accepting Bitcoin Lightning payments',
        website: 'https://bitcoinlistings.org',
        api_version: '1.0'
      },
      error: {
        message: 'Failed to generate business directory',
        code: 'GENERATION_ERROR',
        timestamp: new Date().toISOString()
      },
      businesses: {}
    }

    return new NextResponse(JSON.stringify(errorResponse, null, 2), {
      status: 500,
      headers: {
        'Content-Type': 'application/json',
        'Access-Control-Allow-Origin': '*'
      }
    })
  }
}

// Handle OPTIONS requests for CORS preflight
export async function OPTIONS(request: NextRequest) {
  return new NextResponse(null, {
    status: 200,
    headers: {
      'Access-Control-Allow-Origin': '*',
      'Access-Control-Allow-Methods': 'GET, OPTIONS',
      'Access-Control-Allow-Headers': 'Content-Type',
      'Access-Control-Max-Age': '86400'
    }
  })
}
