
import { PrismaClient } from '@prisma/client'

const prisma = new PrismaClient()

// Comprehensive mapping from all existing categories to new standardized categories
const COMPREHENSIVE_CATEGORY_MAPPING: Record<string, string> = {
  // Keep the new categories as-is
  'E-commerce': 'E-commerce',
  'Tech': 'Tech',
  'Health': 'Health',
  'Travel': 'Travel',
  'Media': 'Media',
  'Education': 'Education',
  'Sustainability': 'Sustainability',
  'Services': 'Services',
  'Food & Beverages': 'Food & Beverages',
  'Apparel': 'Apparel',
  'Art & Collectibles': 'Art & Collectibles',
  'Legal & Services': 'Legal & Services',
  'Charity': 'Charity',
  'Other': 'Other',
  
  // Map existing categories to new ones
  'Agriculture': 'Sustainability',
  'Automotive': 'Services',
  'Fashion': 'Apparel',
  'Fashion/Streetwear': 'Apparel',
  'Food & Beverage': 'Food & Beverages',
  'Footwear': 'Apparel',
  'Health & Wellness': 'Health',
  'Home & Living': 'Services',
  'Mining': 'Tech',
  'Personal Care': 'Health',
  'Politics': 'Other',
  'Tech/Platform': 'Tech'
}

async function finalCategoryCleanup() {
  console.log('🔄 Starting comprehensive category cleanup...')

  try {
    // Get current categories to see what we're working with
    const businesses = await prisma.business.findMany({ select: { category: true } })
    const currentCategories = [...new Set(businesses.map(b => b.category).filter(Boolean))].sort()
    console.log('📋 Current categories found:', currentCategories)

    // Update businesses
    console.log('\n📋 Cleaning up business categories...')
    let businessUpdateCount = 0
    
    for (const [existingCategory, newCategory] of Object.entries(COMPREHENSIVE_CATEGORY_MAPPING)) {
      if (existingCategory === newCategory) continue // Skip if already correct
      
      const result = await prisma.business.updateMany({
        where: {
          category: existingCategory
        },
        data: {
          category: newCategory
        }
      })
      
      if (result.count > 0) {
        console.log(`   ✅ Updated ${result.count} businesses: "${existingCategory}" → "${newCategory}"`)
        businessUpdateCount += result.count
      }
    }

    // Update submissions
    console.log('\n📝 Cleaning up submission categories...')
    let submissionUpdateCount = 0
    
    for (const [existingCategory, newCategory] of Object.entries(COMPREHENSIVE_CATEGORY_MAPPING)) {
      if (existingCategory === newCategory) continue
      
      const result = await prisma.submission.updateMany({
        where: {
          category: existingCategory
        },
        data: {
          category: newCategory
        }
      })
      
      if (result.count > 0) {
        console.log(`   ✅ Updated ${result.count} submissions: "${existingCategory}" → "${newCategory}"`)
        submissionUpdateCount += result.count
      }
    }

    // Update change requests - original categories
    console.log('\n🔄 Cleaning up change request original categories...')
    let changeRequestOriginalCount = 0
    
    for (const [existingCategory, newCategory] of Object.entries(COMPREHENSIVE_CATEGORY_MAPPING)) {
      if (existingCategory === newCategory) continue
      
      const result = await prisma.changeRequest.updateMany({
        where: {
          originalCategory: existingCategory
        },
        data: {
          originalCategory: newCategory
        }
      })
      
      if (result.count > 0) {
        console.log(`   ✅ Updated ${result.count} change request original categories: "${existingCategory}" → "${newCategory}"`)
        changeRequestOriginalCount += result.count
      }
    }

    // Update change requests - proposed categories
    console.log('\n🔄 Cleaning up change request proposed categories...')
    let changeRequestProposedCount = 0
    
    for (const [existingCategory, newCategory] of Object.entries(COMPREHENSIVE_CATEGORY_MAPPING)) {
      if (existingCategory === newCategory) continue
      
      const result = await prisma.changeRequest.updateMany({
        where: {
          proposedCategory: existingCategory
        },
        data: {
          proposedCategory: newCategory
        }
      })
      
      if (result.count > 0) {
        console.log(`   ✅ Updated ${result.count} change request proposed categories: "${existingCategory}" → "${newCategory}"`)
        changeRequestProposedCount += result.count
      }
    }

    console.log('\n🎉 Comprehensive cleanup completed successfully!')
    console.log(`📊 Summary:`)
    console.log(`   • ${businessUpdateCount} businesses updated`)
    console.log(`   • ${submissionUpdateCount} submissions updated`)
    console.log(`   • ${changeRequestOriginalCount} change request original categories updated`)
    console.log(`   • ${changeRequestProposedCount} change request proposed categories updated`)
    console.log(`   • Total: ${businessUpdateCount + submissionUpdateCount + changeRequestOriginalCount + changeRequestProposedCount} records updated`)

    // Show final category distribution
    console.log('\n📊 Final category distribution:')
    const finalBusinesses = await prisma.business.findMany({ select: { category: true } })
    const finalCategories = finalBusinesses.reduce((acc, b) => {
      const cat = b.category || 'No Category'
      acc[cat] = (acc[cat] || 0) + 1
      return acc
    }, {} as Record<string, number>)
    
    Object.entries(finalCategories).sort().forEach(([category, count]) => {
      console.log(`   • ${category}: ${count}`)
    })

  } catch (error) {
    console.error('❌ Cleanup failed:', error)
    throw error
  } finally {
    await prisma.$disconnect()
  }
}

// Run the cleanup
if (require.main === module) {
  finalCategoryCleanup()
    .then(() => {
      console.log('✅ Final category cleanup script finished successfully')
      process.exit(0)
    })
    .catch((error) => {
      console.error('❌ Final category cleanup script failed:', error)
      process.exit(1)
    })
}

export { finalCategoryCleanup, COMPREHENSIVE_CATEGORY_MAPPING }
