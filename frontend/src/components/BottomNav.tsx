import { useNavigate } from 'react-router-dom'
import { useAuthContext } from '../context/AuthContext'

export function BottomNav() {
  const navigate = useNavigate()
  const { user } = useAuthContext()

  const routes = [
    { label: 'تمرین‌ها', path: '/drills' },
    { label: 'بازبینی', path: '/review' },
    { label: 'دفتر خطا', path: '/vault' },
  ]

  return (
    <div className="fixed bottom-0 left-0 right-0 border-t bg-white shadow-xl z-50">
      <div className="max-w-7xl mx-auto flex items-center justify-center space-x-6 px-4 py-2">
        {routes.map((route) => (
          <button
            key={route.label}
            onClick={() => navigate(route.path)}
            className={`flex-1 py-2 px-3 rounded text-sm ${
              window.location.pathname === route.path
                ? 'bg-primary text-white font-medium'
                : 'text-gray-600 hover:text-primary'
            }`}
            aria-label={route.label}
          >
            {route.label}
          </button>
        ))}
      </div>
    </div>
  )
}
