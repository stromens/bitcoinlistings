
import { PrismaClient } from '@prisma/client';

const prisma = new PrismaClient();

async function cleanupEUData() {
  console.log('🧹 Starting EU cleanup...');
  
  try {
    // Find Germany country
    const germany = await prisma.country.findFirst({
      where: { name: 'Germany' }
    });
    
    if (!germany) {
      console.error('❌ Germany country not found in database');
      return;
    }
    
    // Find EU countries
    const euCountries = await prisma.country.findMany({
      where: {
        OR: [
          { name: { contains: 'European Union' } },
          { code: 'EU' },
          { name: 'EU' }
        ]
      }
    });
    
    console.log(`📍 Found ${euCountries.length} EU-related countries to clean up`);
    
    // Update businesses using EU countries to use Germany instead
    for (const euCountry of euCountries) {
      const businesses = await prisma.business.findMany({
        where: { countryId: euCountry.id }
      });
      
      console.log(`🏢 Found ${businesses.length} businesses using ${euCountry.name}`);
      
      for (const business of businesses) {
        await prisma.business.update({
          where: { id: business.id },
          data: { 
            countryId: germany.id,
            description: business.description?.replace(/European Union/g, 'European') || business.description
          }
        });
        console.log(`✅ Updated business: ${business.name} -> Germany`);
      }
      
      // Update submissions using EU countries to use Germany instead
      const submissions = await prisma.submission.findMany({
        where: { countryId: euCountry.id }
      });
      
      console.log(`📝 Found ${submissions.length} submissions using ${euCountry.name}`);
      
      for (const submission of submissions) {
        await prisma.submission.update({
          where: { id: submission.id },
          data: { 
            countryId: germany.id,
            description: submission.description?.replace(/European Union/g, 'European') || submission.description
          }
        });
        console.log(`✅ Updated submission: ${submission.name} -> Germany`);
      }
    }
    
    // Delete EU countries
    for (const euCountry of euCountries) {
      await prisma.country.delete({
        where: { id: euCountry.id }
      });
      console.log(`🗑️  Deleted country: ${euCountry.name} (${euCountry.code})`);
    }
    
    console.log('✅ EU cleanup completed successfully!');
    
  } catch (error) {
    console.error('❌ Error during cleanup:', error);
  } finally {
    await prisma.$disconnect();
  }
}

cleanupEUData().catch(console.error);
