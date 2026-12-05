
import 'dotenv/config'
import { PrismaClient } from '@prisma/client'

const prisma = new PrismaClient()

async function cleanEditIndicators() {
  try {
    console.log('Cleaning edit indicators from database...')
    
    // Find and clean the Acme Acres entry
    const acmeAcres = await prisma.business.findFirst({
      where: { name: 'Acme Acres' }
    })
    
    if (acmeAcres) {
      console.log('Found Acme Acres entry with edit indicators')
      
      // Clean the description - remove all "EDITED:" prefixes and repeated text
      let cleanDescription = acmeAcres.description || ''
      cleanDescription = cleanDescription.replace(/EDITED:\s*/g, '') // Remove "EDITED:" prefixes
      cleanDescription = cleanDescription.replace(/twstjfjfkfkff/g, '') // Remove test gibberish
      cleanDescription = cleanDescription.replace(/(.+?)\1+/g, '$1') // Remove repeated text
      cleanDescription = cleanDescription.trim()
      
      // Set to original clean description
      cleanDescription = 'Homestead offering farm goods and supplies.'
      
      // Clean the website URL - remove "-edited" part
      let cleanWebsite = acmeAcres.website || ''
      cleanWebsite = cleanWebsite.replace('-edited', '')
      
      // Update the entry
      await prisma.business.update({
        where: { id: acmeAcres.id },
        data: {
          description: cleanDescription,
          website: cleanWebsite
        }
      })
      
      console.log('✅ Cleaned Acme Acres entry:')
      console.log(`   Description: "${cleanDescription}"`)
      console.log(`   Website: "${cleanWebsite}"`)
    }
    
    // Look for any other entries with "EDITED" in description or website
    const otherEditedEntries = await prisma.business.findMany({
      where: {
        OR: [
          { description: { contains: 'EDITED', mode: 'insensitive' } },
          { website: { contains: 'edited', mode: 'insensitive' } },
          { name: { contains: 'EDITED', mode: 'insensitive' } }
        ]
      }
    })
    
    if (otherEditedEntries.length > 0) {
      console.log(`Found ${otherEditedEntries.length} other entries with edit indicators:`)
      otherEditedEntries.forEach(entry => {
        console.log(`   - ${entry.name}: ${entry.description?.substring(0, 50) || 'No description'}...`)
      })
    } else {
      console.log('✅ No other entries found with edit indicators')
    }
    
    console.log('Edit indicator cleanup completed!')
    
  } catch (error) {
    console.error('Error cleaning edit indicators:', error)
  } finally {
    await prisma.$disconnect()
  }
}

cleanEditIndicators()
