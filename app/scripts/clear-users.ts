import { config } from 'dotenv';
config();

import { PrismaClient } from '@prisma/client';

const prisma = new PrismaClient();

async function clearUsers() {
  if (process.env.CONFIRM_CLEAR_USERS !== 'yes') {
    throw new Error('Refusing to delete all users: set CONFIRM_CLEAR_USERS=yes');
  }
  console.log('🗑️ Clearing existing users...');
  await prisma.user.deleteMany({});
  console.log('✅ Users cleared');
}

clearUsers()
  .catch((e) => {
    console.error('❌ Clear failed:', e);
    process.exit(1);
  })
  .finally(async () => {
    await prisma.$disconnect();
  });
