import {
  createContext,
  useContext,
  useEffect,
  useState,
  type ReactNode,
} from 'react'
import {
  getBaleInitData,
  initBaleWebApp,
  isBaleEnvironment,
  getTenantSlugFromUrl,
} from '../lib/bale'
import { getMe, authBaleMiniApp, type UserOut } from '../lib/api'

export interface AuthContextValue {
  user: UserOut | null
  loading: boolean
  loginWithBale: () => void
  setJwtToken: (token: string) => void
  logout: () => void
}

export const AuthContext = createContext<AuthContextValue | undefined>(undefined)

export const useAuthContext = (): AuthContextValue => {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuthContext must be used within an AuthProvider')
  return ctx
}

/** Backwards-compatible alias used by earlier scaffold code. */
export const useAuth = useAuthContext

function DevLoginScreen({ onDevLogin }: { onDevLogin: () => void }) {
  return (
    <div
      data-testid="dev-login"
      dir="rtl"
      className="min-h-screen flex flex-col items-center justify-center gap-4 p-6 text-center"
    >
      <h1 className="text-2xl font-bold">ورود به کونکور</h1>
      <p className="text-gray-600">
        برای ورود با حساب بله، این مینی‌اپ را از داخل پیام‌رسان بله باز کنید.
      </p>
      <button
        type="button"
        onClick={onDevLogin}
        className="px-4 py-2 rounded bg-primary text-white hover:bg-primary-dark"
      >
        ورود آزمایشی
      </button>
    </div>
  )
}

export const AuthProvider = ({ children }: { children: ReactNode }) => {
  const [user, setUser] = useState<UserOut | null>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    let mounted = true

    const init = async () => {
      // 1. Check for a valid JWT in sessionStorage.
      const storedToken = sessionStorage.getItem('token')
      if (storedToken) {
        try {
          const me = await getMe()
          if (!mounted) return
          setUser(me.user)
          setLoading(false)
          return
        } catch {
          sessionStorage.removeItem('token')
        }
      }

      // 2. Try Bale Mini App initData.
      if (isBaleEnvironment()) {
        const initData = getBaleInitData()
        if (initData) {
          const tenantSlug = getTenantSlugFromUrl()
          try {
            const tokenResponse = await authBaleMiniApp({ tenantSlug, initData })
            sessionStorage.setItem('token', tokenResponse.access_token)
            initBaleWebApp()
            if (!mounted) return
            setUser(tokenResponse.user)
            setLoading(false)
            return
          } catch {
            // Fall through to the dev fallback login screen.
          }
        }
      }

      // 3. Local dev fallback.
      if (mounted) setLoading(false)
    }

    init()

    return () => {
      mounted = false
    }
  }, [])

  const loginWithBale = () => {
    initBaleWebApp()
  }

  const setJwtToken = (token: string) => {
    sessionStorage.setItem('token', token)
  }

  const logout = () => {
    setUser(null)
    sessionStorage.removeItem('token')
  }

  const loginAsDev = () => {
    sessionStorage.setItem('token', 'dev-token')
    setUser({
      id: 'dev-user',
      tenant_id: 'dev-tenant',
      bale_user_id: null,
      full_name: 'کاربر آزمایشی',
      role: 'student',
    })
  }

  if (loading) {
    return (
      <div
        data-testid="auth-loading"
        dir="rtl"
        className="min-h-screen flex items-center justify-center text-gray-600"
      >
        در حال بارگذاری…
      </div>
    )
  }

  if (!user) {
    return <DevLoginScreen onDevLogin={loginAsDev} />
  }

  return (
    <AuthContext.Provider value={{ user, loading, loginWithBale, setJwtToken, logout }}>
      {children}
    </AuthContext.Provider>
  )
}

export default AuthContext
