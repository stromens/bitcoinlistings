
const { PrismaClient } = require('@prisma/client');
const prisma = new PrismaClient();

async function checkData() {
  try {
    console.log('Checking change requests...');
    const changeRequests = await prisma.changeRequest.findMany({
      take: 5
    });
    console.log('Change requests found:', changeRequests.length);
    
    if (changeRequests.length > 0) {
      console.log('Sample change request:', changeRequests[0]);
    }
    
    console.log('Checking admin users...');
    const users = await prisma.user.findMany({
      where: { role: { in: ['admin', 'moderator'] } }
    });
    console.log('Admin/moderator users found:', users.length);
    
  } catch (error) {
    console.error('Database error:', error);
  }
  await prisma.$disconnect();
}

checkData();
