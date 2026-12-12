import { beforeEach, describe, expect, it, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import { AuthProvider, useAuthContext } from '../context/AuthContext'
import { authBaleMiniApp, getMe } from '../lib/api'

vi.mock('../lib/api', () => ({
  authBaleMiniApp: vi.fn(),
  getMe: vi.fn(),
}))

const mockedAuthBaleMiniApp = vi.mocked(authBaleMiniApp)
const mockedGetMe = vi.mocked(getMe)

function UserProbe() {
  const { user, loading } = useAuthContext()
  if (loading) return <div data-testid="probe-loading">loading</div>
  return <div data-testid="probe-user">{user?.full_name ?? 'anonymous'}</div>
}

describe('AuthContext', () => {
  beforeEach(() => {
    mockedAuthBaleMiniApp.mockReset()
    mockedGetMe.mockReset()
    sessionStorage.clear()
    delete window.Bale
  })

  it('exchanges Bale initData for a JWT, stores it, and exposes the user', async () => {
    const initData = 'query_id=1&auth_date=1700000000&hash=abc123'
    window.Bale = { WebApp: { initData } }

    mockedAuthBaleMiniApp.mockResolvedValue({
      access_token: 'jwt-token-from-bale',
      token_type: 'bearer',
      user: {
        id: 'user-1',
        tenant_id: 'tenant-1',
        bale_user_id: 42,
        full_name: 'علی رضایی',
        role: 'student',
      },
    })

    render(
      <AuthProvider>
        <UserProbe />
      </AuthProvider>
    )

    expect(await screen.findByTestId('probe-user')).toHaveTextContent('علی رضایی')
    expect(sessionStorage.getItem('token')).toBe('jwt-token-from-bale')
    expect(mockedAuthBaleMiniApp).toHaveBeenCalledWith({
      tenantSlug: 'default',
      initData,
    })
  })

  it('renders the dev fallback login when initData is absent and no token is stored', async () => {
    render(
      <AuthProvider>
        <div data-testid="app-content">app</div>
      </AuthProvider>
    )

    expect(await screen.findByTestId('dev-login')).toBeInTheDocument()
    expect(screen.queryByTestId('app-content')).not.toBeInTheDocument()
    expect(mockedAuthBaleMiniApp).not.toHaveBeenCalled()
  })
})
