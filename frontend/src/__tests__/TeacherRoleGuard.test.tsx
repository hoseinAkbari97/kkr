import { describe, expect, it, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import { MemoryRouter, Route, Routes } from 'react-router-dom'
import { RequireTeacher } from '../features/teacher/RequireTeacher'
import { AuthContext, type AuthContextValue } from '../context/AuthContext'
import type { UserOut } from '../lib/api'

function makeUser(role: string): UserOut {
  return {
    id: 'user-1',
    tenant_id: 'tenant-1',
    bale_user_id: 42,
    full_name: 'کاربر آزمایشی',
    role,
  }
}

function renderGuard(user: UserOut) {
  const authValue: AuthContextValue = {
    user,
    loading: false,
    loginWithBale: vi.fn(),
    setJwtToken: vi.fn(),
    logout: vi.fn(),
  }

  return render(
    <MemoryRouter initialEntries={['/teacher/drills']}>
      <AuthContext.Provider value={authValue}>
        <Routes>
          <Route element={<RequireTeacher />}>
            <Route
              path="/teacher/drills"
              element={<div data-testid="teacher-panel">teacher panel</div>}
            />
          </Route>
          <Route
            path="/drills"
            element={<div data-testid="drills-page">drills</div>}
          />
        </Routes>
      </AuthContext.Provider>
    </MemoryRouter>
  )
}

describe('RequireTeacher', () => {
  it('redirects students from /teacher/* to /drills', () => {
    renderGuard(makeUser('student'))

    expect(screen.getByTestId('drills-page')).toBeInTheDocument()
    expect(screen.queryByTestId('teacher-panel')).not.toBeInTheDocument()
  })

  it('allows teachers to open the teacher dashboard', () => {
    renderGuard(makeUser('teacher'))

    expect(screen.getByTestId('teacher-panel')).toBeInTheDocument()
    expect(screen.queryByTestId('drills-page')).not.toBeInTheDocument()
  })

  it('allows admins to open the teacher dashboard', () => {
    renderGuard(makeUser('admin'))

    expect(screen.getByTestId('teacher-panel')).toBeInTheDocument()
  })
})
