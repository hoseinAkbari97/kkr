import { Navigate, Outlet } from 'react-router-dom'
import { useAuthContext } from '../../context/AuthContext'

/**
 * Role gate for `/teacher/*` routes. Students (and anonymous users) are sent to
 * the drill catalogue; only teachers and admins see authoring/analytics pages.
 */
export function RequireTeacher() {
  const { user } = useAuthContext()

  if (!user || (user.role !== 'teacher' && user.role !== 'admin')) {
    return <Navigate to="/drills" replace />
  }

  return <Outlet />
}
