
import { PrismaClient } from '@prisma/client'

const prisma = new PrismaClient()

// Mapping from old categories to new categories
const CATEGORY_MAPPING: Record<string, string> = {
  'Restaurant': 'Food & Beverages',
  'E-commerce': 'E-commerce',
  'Healthcare': 'Health',
  'Finance': 'Legal & Services',
  'Technology': 'Tech',
  'Retail': 'E-commerce',
  'Services': 'Services',
  'Entertainment': 'Media',
  'Education': 'Education',
  'Travel': 'Travel',
  'Real Estate': 'Services',
  'Professional Services': 'Legal & Services',
  'Other': 'Other'
}

async function migrateCategoriesData() {
  console.log('🔄 Starting category migration...')

  try {
    // Update businesses
    console.log('📋 Migrating business categories...')
    let businessUpdateCount = 0
    
    for (const [oldCategory, newCategory] of Object.entries(CATEGORY_MAPPING)) {
      const result = await prisma.business.updateMany({
        where: {
          category: oldCategory
        },
        data: {
          category: newCategory
        }
      })
      
      if (result.count > 0) {
        console.log(`   ✅ Updated ${result.count} businesses: "${oldCategory}" → "${newCategory}"`)
        businessUpdateCount += result.count
      }
    }

    // Update submissions
    console.log('📝 Migrating submission categories...')
    let submissionUpdateCount = 0
    
    for (const [oldCategory, newCategory] of Object.entries(CATEGORY_MAPPING)) {
      const result = await prisma.submission.updateMany({
        where: {
          category: oldCategory
        },
        data: {
          category: newCategory
        }
      })
      
      if (result.count > 0) {
        console.log(`   ✅ Updated ${result.count} submissions: "${oldCategory}" → "${newCategory}"`)
        submissionUpdateCount += result.count
      }
    }

    // Update change requests - original categories
    console.log('🔄 Migrating change request original categories...')
    let changeRequestOriginalCount = 0
    
    for (const [oldCategory, newCategory] of Object.entries(CATEGORY_MAPPING)) {
      const result = await prisma.changeRequest.updateMany({
        where: {
          originalCategory: oldCategory
        },
        data: {
          originalCategory: newCategory
        }
      })
      
      if (result.count > 0) {
        console.log(`   ✅ Updated ${result.count} change request original categories: "${oldCategory}" → "${newCategory}"`)
        changeRequestOriginalCount += result.count
      }
    }

    // Update change requests - proposed categories
    console.log('🔄 Migrating change request proposed categories...')
    let changeRequestProposedCount = 0
    
    for (const [oldCategory, newCategory] of Object.entries(CATEGORY_MAPPING)) {
      const result = await prisma.changeRequest.updateMany({
        where: {
          proposedCategory: oldCategory
        },
        data: {
          proposedCategory: newCategory
        }
      })
      
      if (result.count > 0) {
        console.log(`   ✅ Updated ${result.count} change request proposed categories: "${oldCategory}" → "${newCategory}"`)
        changeRequestProposedCount += result.count
      }
    }

    console.log('\n🎉 Migration completed successfully!')
    console.log(`📊 Summary:`)
    console.log(`   • ${businessUpdateCount} businesses updated`)
    console.log(`   • ${submissionUpdateCount} submissions updated`)
    console.log(`   • ${changeRequestOriginalCount} change request original categories updated`)
    console.log(`   • ${changeRequestProposedCount} change request proposed categories updated`)
    console.log(`   • Total: ${businessUpdateCount + submissionUpdateCount + changeRequestOriginalCount + changeRequestProposedCount} records updated`)

  } catch (error) {
    console.error('❌ Migration failed:', error)
    throw error
  } finally {
    await prisma.$disconnect()
  }
}

// Run the migration
if (require.main === module) {
  migrateCategoriesData()
    .then(() => {
      console.log('✅ Category migration script finished successfully')
      process.exit(0)
    })
    .catch((error) => {
      console.error('❌ Category migration script failed:', error)
      process.exit(1)
    })
}

export { migrateCategoriesData, CATEGORY_MAPPING }
