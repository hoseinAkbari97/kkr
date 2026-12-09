import { createContext, useContext, useState, useEffect } from 'react'
import { getBaleInitData, initBaleWebApp, isBaleEnvironment, getTenantSlugFromUrl } from '../lib/bale'
import { getMe, authBaleMiniApp } from '../lib/api'

interface AuthContextType {
  user: any
  loading: boolean
  loginWithBale: () => void
  setJwtToken: (token: string) => void
  logout: () => void
}

const AuthContext = createContext<AuthContextType | undefined>(undefined)

export const useAuth = () => {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used within an AuthProvider')
  return ctx
}

export const AuthProvider = ({ children }: { children: React.ReactNode }) => {
  const [user, setUser] = useState<any>(null)
  const [loading, setLoading] = useState(true)

  useEffect(() => {
    let mounted = true

    const init = async () => {
      // 1. Check for valid JWT in sessionStorage
      const storedToken = sessionStorage.getItem('token')
      if (storedToken) {
        try {
          const me = await getMe()
          setUser(me)
          sessionStorage.setItem('token', me.id.toString())
          setLoading(false)
          if (mounted) return
        } catch (e) {
          sessionStorage.removeItem('token')
        }
      }

      // 2. Try Bale Mini App initData
      if (isBaleEnvironment()) {
        const initData = getBaleInitData()
        if (initData) {
          const tenantSlug = getTenantSlugFromUrl()
          try {
            const me = await authBaleMiniApp({ tenantSlug, initData })
            setUser(me)
            sessionStorage.setItem('token', me.id.toString())
            setLoading(false)
            initBaleWebApp()
            if (mounted) return
          } catch (e) {
            // fall through to dev fallback
          }
        }
      }

      // 3. Local dev fallback
      setLoading(false)
      if (mounted) return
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

  return (
    <AuthContext.Provider value={{ user, loading, loginWithBale, setJwtToken, logout }}>
      {children}
    </AuthContext.Provider>
  )
}

export default AuthContext
