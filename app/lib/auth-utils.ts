
import { getServerSession } from 'next-auth'
import { authOptions } from '@/lib/auth'
import { prisma } from '@/lib/db'

export type UserRole = 'user' | 'moderator' | 'admin'

export interface AuthorizedUser {
  id: string
  email: string
  name?: string | null
  role: UserRole
}

/**
 * Check if the current session has the required role or higher
 */
export async function requireAuth(requiredRole: UserRole): Promise<{ user: AuthorizedUser | null; error?: string }> {
  try {
    const session = await getServerSession(authOptions)
    
    if (!session?.user?.email) {
      return { user: null, error: 'Unauthorized: No session found' }
    }

    const user = await prisma.user.findUnique({
      where: { email: session.user.email },
      select: {
        id: true,
        email: true,
        name: true,
        role: true
      }
    })

    if (!user) {
      return { user: null, error: 'Unauthorized: User not found' }
    }

    const userRole = user.role as UserRole
    const hasPermission = hasRolePermission(userRole, requiredRole)

    if (!hasPermission) {
      return { user: null, error: `Unauthorized: ${requiredRole} role required` }
    }

    return { user: { ...user, role: userRole } }
  } catch (error) {
    console.error('Auth error:', error)
    return { user: null, error: 'Internal auth error' }
  }
}

/**
 * Check if a user role has permission for a required role
 */
export function hasRolePermission(userRole: UserRole, requiredRole: UserRole): boolean {
  const roleHierarchy: Record<UserRole, number> = {
    user: 0,
    moderator: 1,
    admin: 2
  }

  return roleHierarchy[userRole] >= roleHierarchy[requiredRole]
}

/**
 * Check if user can perform admin-only actions (not available to moderators)
 */
export function canPerformAdminOnlyActions(userRole: UserRole): boolean {
  return userRole === 'admin'
}

/**
 * Get current user info without requiring specific permissions
 */
export async function getCurrentUser(): Promise<{ user: AuthorizedUser | null; error?: string }> {
  try {
    const session = await getServerSession(authOptions)
    
    if (!session?.user?.email) {
      return { user: null, error: 'No session found' }
    }

    const user = await prisma.user.findUnique({
      where: { email: session.user.email },
      select: {
        id: true,
        email: true,
        name: true,
        role: true
      }
    })

    if (!user) {
      return { user: null, error: 'User not found' }
    }

    return { user: { ...user, role: user.role as UserRole } }
  } catch (error) {
    console.error('Get current user error:', error)
    return { user: null, error: 'Internal error' }
  }
}
