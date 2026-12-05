
import { PrismaClient } from '@prisma/client';
import { hashPassword, resolveAdminPassword } from './admin-password';
import { ALL_COUNTRY_MAPPINGS } from '@/lib/country-mapping';

const prisma = new PrismaClient();

// Use comprehensive country mappings from utility
const countries = ALL_COUNTRY_MAPPINGS;

const sampleBusinesses = [
  // Existing businesses
  { name: 'Tesla', country: 'US', lightningAccepted: false, website: 'https://tesla.com', description: 'Electric vehicle manufacturer' },
  { name: 'Microsoft', country: 'US', lightningAccepted: true, website: 'https://microsoft.com', description: 'Software and cloud services' },
  { name: 'Strike', country: 'US', lightningAccepted: true, website: 'https://strike.me', description: 'Lightning payment platform' },
  { name: 'Shopify', country: 'CA', lightningAccepted: true, website: 'https://shopify.com', description: 'E-commerce platform' },
  { name: 'River Financial', country: 'US', lightningAccepted: true, website: 'https://river.com', description: 'Bitcoin financial services' },
  { name: 'Bitrefill', country: 'SE', lightningAccepted: true, website: 'https://bitrefill.com', description: 'Gift cards and mobile refills' },
  { name: 'LNBITS', country: 'GB', lightningAccepted: true, website: 'https://lnbits.com', description: 'Lightning wallet and payment processor' },
  { name: 'Fold', country: 'US', lightningAccepted: true, website: 'https://foldapp.com', description: 'Bitcoin rewards and payments' },
  { name: 'Lightning Labs', country: 'US', lightningAccepted: true, website: 'https://lightning.engineering', description: 'Lightning Network development' },
  { name: 'Blockstream', country: 'CA', lightningAccepted: true, website: 'https://blockstream.com', description: 'Bitcoin and Lightning infrastructure' },
  { name: 'Phoenix Wallet', country: 'FR', lightningAccepted: true, website: 'https://phoenix.acinq.co', description: 'Lightning mobile wallet' },
  { name: 'Bitcoin Beach', country: 'SV', lightningAccepted: true, website: 'https://bitcoinbeach.com', description: 'Bitcoin community initiative' },
  
  // Previously problematic countries - now with correct flags
  { name: 'Croatian Bank', country: 'Croatia', lightningAccepted: true, website: 'https://example-croatia.com', description: 'Croatian financial services' },
  { name: 'South African Exchange', country: 'South Africa', lightningAccepted: true, website: 'https://example-za.com', description: 'Bitcoin exchange in South Africa' },
  { name: 'EU Fintech', country: 'Germany', lightningAccepted: true, website: 'https://example-eu.com', description: 'European fintech company' },
  { name: 'Paraguay Payments', country: 'Paraguay', lightningAccepted: true, website: 'https://example-py.com', description: 'Payment processor in Paraguay' },
  { name: 'Costa Rica Bitcoin', country: 'Costa Rica', lightningAccepted: true, website: 'https://example-cr.com', description: 'Bitcoin services in Costa Rica' },
  { name: 'Colombian Lightning', country: 'Colombia', lightningAccepted: true, website: 'https://example-co.com', description: 'Lightning services in Colombia' },
  { name: 'Mexican Bitcoin Co', country: 'Mexico', lightningAccepted: false, website: 'https://example-mx.com', description: 'Bitcoin company in Mexico' },
  { name: 'Georgian Fintech', country: 'Georgia', lightningAccepted: true, website: 'https://example-ge.com', description: 'Fintech company in Georgia' },
  { name: 'UAE Crypto Hub', country: 'United Arab Emirates', lightningAccepted: false, website: 'https://example-ae.com', description: 'Crypto services in UAE' },
  { name: 'Emirates Bitcoin', country: 'UAE', lightningAccepted: true, website: 'https://example-uae.com', description: 'Bitcoin exchange in Emirates' },
  
  // Worldwide entries to test globe icon
  { name: 'Global Lightning Network', country: 'Worldwide', lightningAccepted: true, website: 'https://global-lightning.com', description: 'Worldwide Lightning Network services' },
  { name: 'International Bitcoin', country: 'Global', lightningAccepted: true, website: 'https://international-btc.com', description: 'Global Bitcoin payment solutions' },
  { name: 'World Crypto Exchange', country: 'World', lightningAccepted: false, website: 'https://world-crypto.com', description: 'International cryptocurrency exchange' },
];

async function main() {
  console.log('🌱 Starting seed...');

  // Create admin user only when ADMIN_EMAIL is given. Password comes from ADMIN_PASSWORD
  // or is generated into ADMIN_PASSWORD_FILE; it is never printed.
  const adminEmail = (process.env.ADMIN_EMAIL || '').trim().toLowerCase();
  let adminUser: { email: string } | null = null;
  if (adminEmail) {
    const hashedPassword = await hashPassword(resolveAdminPassword());
    adminUser = await prisma.user.upsert({
      where: { email: adminEmail },
      update: {},
      create: {
        email: adminEmail,
        name: 'Admin',
        password: hashedPassword,
        role: 'admin',
      },
    });
    console.log('✅ Admin user ready:', adminUser.email);
  } else {
    console.log('ℹ️ ADMIN_EMAIL not set: no admin user created');
  }

  // Create countries using comprehensive mapping
  console.log('🌍 Creating countries...');
  const createdCountries: Record<string, any> = {};
  
  for (const country of countries) {
    const createdCountry = await prisma.country.upsert({
      where: { code: country.code },
      update: {
        name: country.name,
        flagUrl: country.flagUrl,
      },
      create: {
        name: country.name,
        code: country.code,
        flagUrl: country.flagUrl,
      },
    });
    createdCountries[country.code] = createdCountry;
    console.log(`✅ Country created/updated: ${country.name}`);
  }

  // Create businesses
  console.log('🏢 Creating businesses...');
  
  // Clear existing businesses first (for development)
  await prisma.business.deleteMany({});
  
  for (const business of sampleBusinesses) {
    // Find country by name or code
    let countryRecord = createdCountries[business.country]; // Try exact code match first
    
    if (!countryRecord) {
      // Try to find by name
      countryRecord = Object.values(createdCountries).find((country: any) => 
        country.name.toLowerCase() === business.country.toLowerCase() ||
        country.code.toLowerCase() === business.country.toLowerCase()
      );
    }
    
    // Fallback to US if still not found
    if (!countryRecord) {
      countryRecord = createdCountries['US'];
      console.log(`⚠️  Country "${business.country}" not found for ${business.name}, using US as fallback`);
    }
    
    await prisma.business.create({
      data: {
        name: business.name,
        countryId: countryRecord.id,
        lightningAccepted: business.lightningAccepted,
        website: business.website,
        description: business.description,
        status: 'approved',
      },
    });
    console.log(`✅ Business created: ${business.name} (${countryRecord.name}) (Lightning: ${business.lightningAccepted ? 'Yes' : 'No'})`);
  }

  // Create some sample pending submissions
  console.log('📝 Creating sample pending submissions...');
  const pendingSubmissions = [
    {
      name: 'BitPay',
      country: 'US',
      lightningAccepted: true,
      website: 'https://bitpay.com',
      description: 'Bitcoin payment processor',
      submitterEmail: 'user@example.com'
    },
    {
      name: 'Coinbase',
      country: 'US', 
      lightningAccepted: false,
      website: 'https://coinbase.com',
      description: 'Cryptocurrency exchange',
      submitterEmail: 'crypto@example.com'
    },
    {
      name: 'BTCPay Server',
      country: 'NL',
      lightningAccepted: true,
      website: 'https://btcpayserver.org',
      description: 'Open-source payment processor',
      submitterEmail: 'dev@example.com'
    }
  ];

  for (const submission of pendingSubmissions) {
    const countryRecord = createdCountries[submission.country] || createdCountries['US'];
    
    await prisma.submission.create({
      data: {
        name: submission.name,
        countryId: countryRecord.id,
        lightningAccepted: submission.lightningAccepted,
        website: submission.website,
        description: submission.description,
        submitterEmail: submission.submitterEmail,
        status: 'pending',
      },
    });
    console.log(`✅ Pending submission created: ${submission.name}`);
  }

  console.log('🎉 Seed completed successfully!');
  
  // Print summary
  const businessCount = await prisma.business.count();
  const countryCount = await prisma.country.count();
  const submissionCount = await prisma.submission.count();
  
  console.log('\n📊 Summary:');
  console.log(`Countries: ${countryCount}`);
  console.log(`Businesses: ${businessCount}`);
  console.log(`Pending submissions: ${submissionCount}`);
  if (adminUser) console.log(`Admin user: ${adminUser.email}`);
}

main()
  .catch((e) => {
    console.error('❌ Seed failed:', e);
    process.exit(1);
  })
  .finally(async () => {
    await prisma.$disconnect();
  });
