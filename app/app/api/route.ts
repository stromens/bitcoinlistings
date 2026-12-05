
import { NextRequest, NextResponse } from 'next/server'

export async function GET(request: NextRequest) {
  const baseUrl = request.nextUrl.origin
  
  const apiDocumentation = {
    name: 'BitcoinListings.org API',
    version: '1.0',
    description: 'API for accessing Bitcoin Lightning-accepting business directory',
    endpoints: {
      'Well-Known Business Directory': {
        url: `${baseUrl}/.well-known/business`,
        method: 'GET',
        description: 'Standardized endpoint following RFC 8615 for publishing business directory data',
        format: 'JSON',
        caching: '5 minutes',
        example_usage: [
          `curl ${baseUrl}/.well-known/business`,
          `fetch('${baseUrl}/.well-known/business').then(r => r.json())`
        ]
      },
      'Business Directory (Alternative)': {
        url: `${baseUrl}/.well-known/business.json`,
        method: 'GET',
        description: 'Alternative endpoint with explicit .json extension',
        format: 'JSON',
        caching: '5 minutes'
      },
      'Paginated Business List': {
        url: `${baseUrl}/api/businesses`,
        method: 'GET',
        description: 'Paginated business list with filtering and search capabilities',
        parameters: {
          page: 'Page number (default: 1)',
          limit: 'Items per page (default: 50)',
          country: 'Filter by country ID or "all"',
          lightning: 'Filter by Lightning support: "yes", "no", or "all"',
          category: 'Filter by business category or "all"',
          search: 'Search term for name, description, or category',
          sort: 'Sort order: "name" or "newest"'
        }
      }
    },
    data_format: {
      well_known_structure: {
        version: 'API version',
        generated_at: 'ISO 8601 timestamp of generation',
        source: 'Information about the data source',
        statistics: 'Aggregate statistics about the dataset',
        businesses: {
          '[business_key]': {
            name: 'Business name',
            description: 'Business description',
            category: 'Business category',
            website: 'Business website URL',
            country: {
              name: 'Country name',
              code: 'ISO country code',
              flag_url: 'Country flag URL'
            },
            payment_methods: {
              lightning: 'Boolean - Lightning Network support',
              bitcoin_onchain: 'Boolean - On-chain Bitcoin support',
              traditional: 'Boolean - Traditional payment methods'
            },
            verification_status: 'Verification status (approved/pending/rejected)',
            listing_metadata: {
              id: 'Unique business ID',
              created_at: 'ISO 8601 creation timestamp',
              last_updated: 'ISO 8601 last update timestamp',
              source: 'Data source identifier'
            }
          }
        }
      }
    },
    cors: {
      enabled: true,
      methods: ['GET', 'OPTIONS'],
      headers: ['Content-Type'],
      origin: '*'
    },
    rate_limiting: 'None currently implemented',
    contact: {
      website: baseUrl,
      support: 'Contact through website'
    }
  }

  return NextResponse.json(apiDocumentation, {
    headers: {
      'Content-Type': 'application/json',
      'Access-Control-Allow-Origin': '*',
      'Cache-Control': 'public, max-age=3600'
    }
  })
}
