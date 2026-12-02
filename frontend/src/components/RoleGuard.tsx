import { type ReactNode } from 'react'

import { useAuth, type GroupRole } from '@/contexts/AuthContext'

export function RoleGuard({
  roles,
  fallback = null,
  children,
}: {
  roles: GroupRole[]
  fallback?: ReactNode
  children: ReactNode
}) {
  const { activeGroup } = useAuth()
  if (!activeGroup || !roles.includes(activeGroup.role)) {
    return <>{fallback}</>
  }
  return <>{children}</>
}
