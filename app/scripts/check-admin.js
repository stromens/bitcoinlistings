
const { PrismaClient } = require('@prisma/client')

async function checkAdmin() {
  const prisma = new PrismaClient()
  
  try {
    const users = await prisma.user.findMany({ select: { email: true, role: true } })
    console.log('All users:', users.map(u => ({ email: u.email, role: u.role })))
    
    const adminUsers = await prisma.user.findMany({
      where: { role: 'admin' },
      select: { email: true, role: true }
    })
    
    console.log('Admin users:', adminUsers.map(u => ({ email: u.email, role: u.role })))
    
    if (adminUsers.length === 0) {
      console.log('No admin users found!')
    }
  } catch (error) {
    console.error('Error:', error)
  } finally {
    await prisma.$disconnect()
  }
}

checkAdmin()
