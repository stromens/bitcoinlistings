
import { PrismaClient } from '@prisma/client';

const prisma = new PrismaClient();

async function main() {
  console.log('🌍 Adding European Union business...');

  // Find European Union country
  const euCountry = await prisma.country.findFirst({
    where: { name: 'European Union' }
  });

  if (!euCountry) {
    console.error('❌ European Union country not found in database');
    return;
  }

  // Create a sample business for European Union
  const business = await prisma.business.create({
    data: {
      name: 'EU Bitcoin Hub',
      countryId: euCountry.id,
      lightningAccepted: true,
      website: 'https://eu-bitcoin-hub.com',
      description: 'European Bitcoin and Lightning Network services',
      status: 'approved'
    }
  });

  console.log('✅ European Union business created:', business.name);
  console.log('🎉 European Union will now appear in country filters!');
}

main()
  .catch((e) => {
    console.error('Error:', e);
    process.exit(1);
  })
  .finally(async () => {
    await prisma.$disconnect();
  });
