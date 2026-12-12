import { useLocation, useNavigate } from 'react-router-dom'
import { useAuthContext } from '../context/AuthContext'

export function BottomNav() {
  const navigate = useNavigate()
  const location = useLocation()
  const { user } = useAuthContext()

  if (!user) return null

  const routes = [
    { label: 'تمرین‌ها', path: '/drills' },
    { label: 'بازبینی', path: '/review' },
    { label: 'دفتر خطا', path: '/vault' },
  ]

  if (user.role === 'teacher' || user.role === 'admin') {
    routes.push({ label: 'پنل استاد (Teacher)', path: '/teacher/drills' })
  }

  const isActive = (path: string) =>
    path === '/teacher/drills'
      ? location.pathname.startsWith('/teacher')
      : location.pathname === path

  return (
    <nav className="fixed bottom-0 left-0 right-0 border-t bg-white shadow-xl z-50">
      <div className="max-w-7xl mx-auto flex items-center justify-center gap-6 px-4 py-2">
        {routes.map((route) => (
          <button
            key={route.label}
            type="button"
            onClick={() => navigate(route.path)}
            className={`flex-1 py-2 px-3 rounded text-sm ${
              isActive(route.path)
                ? 'bg-primary text-white font-medium'
                : 'text-gray-600 hover:text-primary'
            }`}
            aria-label={route.label}
            aria-current={isActive(route.path) ? 'page' : undefined}
          >
            {route.label}
          </button>
        ))}
      </div>
    </nav>
  )
}
