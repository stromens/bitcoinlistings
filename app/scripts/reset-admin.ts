import { PrismaClient } from '@prisma/client';
import { hashPassword, requireAdminEmail, resolveAdminPassword } from './admin-password';

// Creates or resets ONE admin account. Does not delete other users or sessions.
// Usage: ADMIN_EMAIL=you@example.com ADMIN_PASSWORD_FILE=/path/pw.txt tsx scripts/reset-admin.ts
//   (or ADMIN_PASSWORD=... instead of ADMIN_PASSWORD_FILE). The password is never printed.
const prisma = new PrismaClient();

async function resetAdmin() {
  const email = requireAdminEmail();
  const password = await hashPassword(resolveAdminPassword());

  const user = await prisma.user.upsert({
    where: { email },
    update: { password, role: 'admin' },
    create: { email, name: process.env.ADMIN_NAME || 'Admin', password, role: 'admin' },
  });
  console.log(`Admin account ready: ${user.email} (role ${user.role})`);
}

resetAdmin()
  .catch((error) => {
    console.error('Error resetting admin:', error instanceof Error ? error.message : error);
    process.exit(1);
  })
  .finally(async () => {
    await prisma.$disconnect();
  });
