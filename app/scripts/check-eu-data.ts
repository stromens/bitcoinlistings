
import { PrismaClient } from '@prisma/client';

const prisma = new PrismaClient();

async function checkEUData() {
  console.log('🔍 Checking for EU-related data...');
  
  // Find EU countries
  const euCountries = await prisma.country.findMany({
    where: {
      OR: [
        { name: { contains: 'European Union' } },
        { code: 'EU' },
        { name: { contains: 'EU' } }
      ]
    },
    include: {
      _count: {
        select: { businesses: true }
      }
    }
  });
  
  console.log('\n📍 EU-related countries found:');
  euCountries.forEach(country => {
    console.log(`- ${country.name} (${country.code}) - ${country._count.businesses} businesses`);
  });
  
  // Find businesses with EU countries
  if (euCountries.length > 0) {
    const euBusinesses = await prisma.business.findMany({
      where: {
        countryId: {
          in: euCountries.map(c => c.id)
        }
      },
      include: {
        country: true
      }
    });
    
    console.log('\n🏢 Businesses using EU countries:');
    euBusinesses.forEach(biz => {
      console.log(`- ${biz.name} (${biz.country.name})`);
    });
  }
  
  await prisma.$disconnect();
}

checkEUData().catch(console.error);
