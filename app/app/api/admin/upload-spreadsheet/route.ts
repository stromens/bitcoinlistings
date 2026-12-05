
import { NextRequest, NextResponse } from 'next/server'
import { PrismaClient } from '@prisma/client'
import { getServerSession } from 'next-auth'
import { authOptions } from '@/lib/auth'
import { findCountryMapping, getFlagUrl, getCountryCode } from '@/lib/country-mapping'

const prisma = new PrismaClient()

export const dynamic = 'force-dynamic'

// Predefined business categories for validation
const BUSINESS_CATEGORIES = [
  'Restaurant',
  'E-commerce', 
  'Healthcare',
  'Finance',
  'Technology',
  'Retail',
  'Services',
  'Entertainment',
  'Education',
  'Travel',
  'Real Estate',
  'Professional Services',
  'Other'
]

// Character limits
const DESCRIPTION_LIMIT = 300
const BUSINESS_NAME_LIMIT = 60

interface ParsedRow {
  Name?: string
  name?: string
  'Business Name'?: string
  'Company Name'?: string
  Country?: string
  country?: string
  Lightning?: string
  lightning?: string
  'Lightning (Yes/No)'?: string
  'Lightning Accepted'?: string
  'Lightning Payment'?: string
  'Lightning Support'?: string
  Website?: string
  website?: string
  'Website (optional)'?: string
  URL?: string
  url?: string
  Description?: string
  description?: string
  'Description (optional)'?: string
  Category?: string
  category?: string
  'Category (optional)'?: string
  'Business Category'?: string
  Categories?: string
  categories?: string
  'Categories (optional)'?: string
  Type?: string
  type?: string
  'Business Type'?: string
  Industry?: string
  industry?: string
  [key: string]: any
}

interface ProcessedBusiness {
  name: string
  country: string
  lightningAccepted: boolean
  website?: string
  description?: string
  category?: string
}

interface ProcessingResult {
  success: boolean
  totalProcessed: number
  successCount: number
  errorCount: number
  duplicateCount: number
  warningCount: number
  errors: string[]
  warnings: string[]
  summary: string
  categoryStats: {
    withCategory: number
    withoutCategory: number
    validCategories: number
    invalidCategories: number
    invalidCategoryValues: string[]
  }
  descriptionStats: {
    withDescription: number
    withoutDescription: number
    truncatedDescriptions: number
  }
}

function extractBusinessData(row: ParsedRow): { business: ProcessedBusiness | null; warnings: string[] } {
  const warnings: string[] = []
  
  // Handle Name column - prioritize exact match first
  const rawName = row['Name'] || row.Name || row.name || row['Business Name'] || row['Company Name'] || ''
  if (!rawName || typeof rawName !== 'string') {
    return { business: null, warnings }
  }
  
  // Trim and check length
  let name = rawName.trim()
  if (name.length > 60) {
    const originalName = name
    name = name.slice(0, 60).trim()
    warnings.push(`Business name "${originalName}" was truncated to "${name}" (60 character limit)`)
  }
  
  // Handle Country column - prioritize exact match first
  const country = row['Country'] || row.Country || row.country || ''
  if (!country || typeof country !== 'string') {
    return { business: null, warnings }
  }

  // Handle Lightning column - prioritize exact user format first
  const lightningRaw = row['Lightning (Yes/No)'] || row.Lightning || row.lightning || 
                      row['Lightning Accepted'] || row['Lightning Payment'] || row['Lightning Support'] || ''
  
  let lightningAccepted = false
  if (typeof lightningRaw === 'string') {
    const lightningStr = lightningRaw.toLowerCase().trim()
    lightningAccepted = lightningStr === 'yes' || lightningStr === 'true' || 
                       lightningStr === '1' || lightningStr === 'accepts' ||
                       lightningStr === 'supported' || lightningStr === 'accept'
  } else if (typeof lightningRaw === 'boolean') {
    lightningAccepted = lightningRaw
  }

  // Handle Website column - prioritize exact user format first
  const website = row['Website (optional)'] || row.Website || row.website || row.URL || row.url || ''
  
  // Handle Description column with enhanced detection and validation
  const rawDescription = row['Description (optional)'] || row.Description || row.description || ''
  let processedDescription: string | undefined = undefined
  
  if (rawDescription && typeof rawDescription === 'string') {
    let trimmedDescription = rawDescription.trim()
    if (trimmedDescription.length > DESCRIPTION_LIMIT) {
      const originalDescription = trimmedDescription
      trimmedDescription = trimmedDescription.slice(0, DESCRIPTION_LIMIT).trim()
      warnings.push(`Description was truncated from ${originalDescription.length} to ${DESCRIPTION_LIMIT} characters`)
    }
    processedDescription = trimmedDescription || undefined
  }

  // Handle Category column with enhanced detection and validation
  const rawCategory = row['Category (optional)'] || row.Category || row.category || 
                     row['Business Category'] || row.Categories || row.categories || 
                     row['Categories (optional)'] || row.Type || row.type || 
                     row['Business Type'] || row.Industry || row.industry || ''
  
  let processedCategory: string | undefined = undefined
  
  if (rawCategory && typeof rawCategory === 'string') {
    let trimmedCategory = rawCategory.trim()
    
    // Handle multiple categories (comma-separated) - take the first one
    if (trimmedCategory.includes(',')) {
      const categories = trimmedCategory.split(',').map(c => c.trim()).filter(c => c.length > 0)
      if (categories.length > 1) {
        warnings.push(`Multiple categories found (${categories.join(', ')}), using first one: "${categories[0]}"`)
      }
      trimmedCategory = categories[0] || ''
    }
    
    if (trimmedCategory) {
      // Check if category is valid (case-insensitive)
      const validCategory = BUSINESS_CATEGORIES.find(cat => 
        cat.toLowerCase() === trimmedCategory.toLowerCase()
      )
      
      if (validCategory) {
        processedCategory = validCategory // Use the properly cased version
      } else {
        // Category is not in our predefined list
        processedCategory = trimmedCategory
        warnings.push(`Unrecognized category "${trimmedCategory}" - consider using one of: ${BUSINESS_CATEGORIES.slice(0, 5).join(', ')}, etc.`)
      }
    }
  }

  return {
    business: {
      name: name,
      country: country.trim(),
      lightningAccepted,
      website: website && typeof website === 'string' ? website.trim() : undefined,
      description: processedDescription,
      category: processedCategory
    },
    warnings
  }
}

async function findOrCreateCountry(countryName: string): Promise<any> {
  const normalizedName = countryName.trim()
  
  // First, try to find existing country in database
  let country = await prisma.country.findFirst({
    where: {
      OR: [
        { name: { equals: normalizedName, mode: 'insensitive' } },
        { code: { equals: normalizedName.toUpperCase(), mode: 'insensitive' } }
      ]
    }
  })

  if (!country) {
    // Use the comprehensive country mapping to get proper data
    const countryMapping = findCountryMapping(normalizedName)
    
    if (countryMapping) {
      // Found in our mapping, use the proper data
      try {
        country = await prisma.country.create({
          data: {
            name: countryMapping.name,
            code: countryMapping.code,
            flagUrl: countryMapping.flagUrl
          }
        })
      } catch (error) {
        // Handle duplicate key error - country might have been created by another process
        country = await prisma.country.findFirst({
          where: {
            OR: [
              { code: countryMapping.code },
              { name: { equals: countryMapping.name, mode: 'insensitive' } }
            ]
          }
        })
        
        if (!country) {
          throw new Error('Failed to create or find country: ' + normalizedName)
        }
      }
    } else {
      // Fallback: create with best-guess values
      const countryCode = getCountryCode(normalizedName)
      const flagUrl = getFlagUrl(normalizedName)
      
      // Check if code already exists
      const existingCode = await prisma.country.findUnique({
        where: { code: countryCode }
      })
      
      const finalCode = existingCode ? `${countryCode}${Date.now().toString().slice(-2)}` : countryCode
      
      try {
        country = await prisma.country.create({
          data: {
            name: normalizedName,
            code: finalCode,
            flagUrl: flagUrl
          }
        })
      } catch (error) {
        country = await prisma.country.findFirst({
          where: {
            name: { equals: normalizedName, mode: 'insensitive' }
          }
        })
        
        if (!country) {
          throw new Error('Failed to create or find country: ' + normalizedName)
        }
      }
    }
  }

  return country
}

async function businessExists(name: string, countryId: string): Promise<boolean> {
  const existing = await prisma.business.findFirst({
    where: {
      AND: [
        { name: { equals: name, mode: 'insensitive' } },
        { countryId: countryId }
      ]
    }
  })
  
  return !!existing
}

async function processBusiness(business: ProcessedBusiness): Promise<{ success: boolean; error?: string }> {
  try {
    const country = await findOrCreateCountry(business.country)
    
    const exists = await businessExists(business.name, country.id)
    if (exists) {
      return { success: false, error: 'Duplicate: ' + business.name + ' in ' + business.country }
    }

    await prisma.business.create({
      data: {
        name: business.name,
        countryId: country.id,
        lightningAccepted: business.lightningAccepted,
        website: business.website || null,
        description: business.description || null,
        category: business.category || null,
        status: 'approved'
      }
    })

    return { success: true }
  } catch (error) {
    const errorMessage = error instanceof Error ? error.message : 'Unknown error'
    return { success: false, error: 'Failed to process ' + business.name + ': ' + errorMessage }
  }
}

export async function POST(request: NextRequest) {
  console.log('📤 Upload API called')
  try {
    console.log('🔐 Checking authentication...')
    const session = await getServerSession(authOptions)
    if (!session?.user || (session.user as any).role !== 'admin') {
      console.log('❌ Unauthorized access attempt')
      return NextResponse.json(
        { error: 'Unauthorized. Admin access required.' },
        { status: 401 }
      )
    }
    console.log('✅ Authentication successful')

    console.log('📋 Processing FormData...')
    const formData = await request.formData()
    const rawDataString = formData.get('data') as string
    
    if (!rawDataString) {
      console.log('❌ No data provided')
      return NextResponse.json(
        { error: 'No data provided' },
        { status: 400 }
      )
    }

    console.log('📊 Parsing JSON data...')
    let rawData: ParsedRow[]
    try {
      rawData = JSON.parse(rawDataString)
      console.log(`✅ Successfully parsed ${rawData.length} rows`)
    } catch (error) {
      console.log('❌ Invalid JSON data:', error)
      return NextResponse.json(
        { error: 'Invalid JSON data' },
        { status: 400 }
      )
    }

    if (!Array.isArray(rawData) || rawData.length === 0) {
      return NextResponse.json(
        { error: 'No valid data rows found in the file' },
        { status: 400 }
      )
    }

    const results: ProcessingResult = {
      success: true,
      totalProcessed: 0,
      successCount: 0,
      errorCount: 0,
      duplicateCount: 0,
      warningCount: 0,
      errors: [],
      warnings: [],
      summary: '',
      categoryStats: {
        withCategory: 0,
        withoutCategory: 0,
        validCategories: 0,
        invalidCategories: 0,
        invalidCategoryValues: []
      },
      descriptionStats: {
        withDescription: 0,
        withoutDescription: 0,
        truncatedDescriptions: 0
      }
    }

    for (let i = 0; i < rawData.length; i++) {
      const row = rawData[i]
      results.totalProcessed++

      try {
        const extractResult = extractBusinessData(row)
        const businessData = extractResult.business
        
        // Handle warnings
        if (extractResult.warnings.length > 0) {
          results.warningCount += extractResult.warnings.length
          extractResult.warnings.forEach(warning => {
            results.warnings.push('Row ' + (i + 1) + ': ' + warning)
          })
        }
        
        if (!businessData) {
          results.errorCount++
          results.errors.push('Row ' + (i + 1) + ': Missing required fields (Name and Country)')
          continue
        }

        if (!businessData.name.trim()) {
          results.errorCount++
          results.errors.push('Row ' + (i + 1) + ': Business name is empty')
          continue
        }

        if (!businessData.country.trim()) {
          results.errorCount++
          results.errors.push('Row ' + (i + 1) + ': Country is empty for business "' + businessData.name + '"')
          continue
        }

        // Track category statistics
        if (businessData.category) {
          results.categoryStats.withCategory++
          const isValidCategory = BUSINESS_CATEGORIES.includes(businessData.category)
          if (isValidCategory) {
            results.categoryStats.validCategories++
          } else {
            results.categoryStats.invalidCategories++
            if (!results.categoryStats.invalidCategoryValues.includes(businessData.category)) {
              results.categoryStats.invalidCategoryValues.push(businessData.category)
            }
          }
        } else {
          results.categoryStats.withoutCategory++
        }

        // Track description statistics
        if (businessData.description) {
          results.descriptionStats.withDescription++
          // Check if description was truncated by looking for truncation warning
          const truncationWarning = extractResult.warnings.find(w => w.includes('Description was truncated'))
          if (truncationWarning) {
            results.descriptionStats.truncatedDescriptions++
          }
        } else {
          results.descriptionStats.withoutDescription++
        }

        const result = await processBusiness(businessData)
        
        if (result.success) {
          results.successCount++
        } else {
          if (result.error?.includes('Duplicate:')) {
            results.duplicateCount++
          } else {
            results.errorCount++
            results.errors.push('Row ' + (i + 1) + ': ' + result.error)
          }
        }

      } catch (error) {
        results.errorCount++
        const errorMessage = error instanceof Error ? error.message : 'Unknown error'
        results.errors.push('Row ' + (i + 1) + ': ' + errorMessage)
      }
    }

    // Generate enhanced summary with category and description info
    let summaryParts: string[] = []
    
    if (results.successCount === results.totalProcessed && results.warningCount === 0) {
      summaryParts.push(`Successfully imported all ${results.successCount} businesses!`)
    } else if (results.successCount > 0) {
      summaryParts.push(`Imported ${results.successCount} of ${results.totalProcessed} businesses`)
      if (results.duplicateCount > 0) summaryParts.push(`${results.duplicateCount} duplicates skipped`)
      if (results.errorCount > 0) summaryParts.push(`${results.errorCount} errors`)
      if (results.warningCount > 0) summaryParts.push(`${results.warningCount} warnings`)
    } else {
      results.success = false
      summaryParts.push('Import failed')
      if (results.errorCount > 0) summaryParts.push(`${results.errorCount} errors`)
      if (results.duplicateCount > 0) summaryParts.push(`${results.duplicateCount} duplicates found`)
      if (results.warningCount > 0) summaryParts.push(`${results.warningCount} warnings`)
    }

    // Add category and description stats to summary
    let additionalInfo: string[] = []
    
    if (results.categoryStats.withCategory > 0) {
      additionalInfo.push(`${results.categoryStats.withCategory} with categories`)
      if (results.categoryStats.invalidCategories > 0) {
        additionalInfo.push(`${results.categoryStats.invalidCategories} with unrecognized categories`)
      }
    }
    
    if (results.descriptionStats.withDescription > 0) {
      additionalInfo.push(`${results.descriptionStats.withDescription} with descriptions`)
      if (results.descriptionStats.truncatedDescriptions > 0) {
        additionalInfo.push(`${results.descriptionStats.truncatedDescriptions} descriptions truncated`)
      }
    }

    if (additionalInfo.length > 0) {
      summaryParts.push(`(${additionalInfo.join(', ')})`)
    }

    results.summary = summaryParts.join(', ').replace(', (', ' (') + '.'

    // Limit errors display
    if (results.errors.length > 10) {
      const remainingErrors = results.errors.length - 10
      results.errors = results.errors.slice(0, 10)
      results.errors.push('... and ' + remainingErrors + ' more errors')
    }

    // Limit warnings display  
    if (results.warnings.length > 10) {
      const remainingWarnings = results.warnings.length - 10
      results.warnings = results.warnings.slice(0, 10)
      results.warnings.push('... and ' + remainingWarnings + ' more warnings')
    }

    console.log('✅ Processing complete, returning results:', {
      success: results.success,
      totalProcessed: results.totalProcessed,
      successCount: results.successCount,
      errorCount: results.errorCount
    })
    
    // Ensure proper response headers and return
    const response = NextResponse.json(results)
    response.headers.set('Content-Type', 'application/json')
    return response

  } catch (error) {
    console.error('❌ Upload spreadsheet error:', error)
    const errorResponse = {
      error: 'Internal server error', 
      details: error instanceof Error ? error.message : 'Unknown error'
    };
    console.log('❌ Returning error response:', errorResponse)
    
    // Ensure proper error response headers
    const response = NextResponse.json(errorResponse, { status: 500 })
    response.headers.set('Content-Type', 'application/json')
    return response
  } finally {
    console.log('📝 Disconnecting Prisma...')
    try {
      await prisma.$disconnect()
      console.log('✅ Prisma disconnected successfully')
    } catch (disconnectError) {
      console.error('❌ Error disconnecting Prisma:', disconnectError)
      // Don't let disconnect errors affect the response
    }
  }
}
