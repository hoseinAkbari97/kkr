import { beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { DrillSolver } from '../features/drills/DrillSolver'
import {
  AuthContext,
  type AuthContextValue,
} from '../context/AuthContext'
import { getDrill, submitDrillItem, type Drill, type UserOut } from '../lib/api'

vi.mock('../lib/api', () => ({
  getDrill: vi.fn(),
  submitDrillItem: vi.fn(),
}))

const mockedGetDrill = vi.mocked(getDrill)
const mockedSubmitDrillItem = vi.mocked(submitDrillItem)

const user: UserOut = {
  id: 'user-1',
  tenant_id: 'tenant-1',
  bale_user_id: 42,
  full_name: 'دانش‌آموز آزمایشی',
  role: 'student',
}

const authValue: AuthContextValue = {
  user,
  loading: false,
  loginWithBale: vi.fn(),
  setJwtToken: vi.fn(),
  logout: vi.fn(),
}

function renderSolver(drillId = 'drill-1') {
  return render(
    <MemoryRouter>
      <AuthContext.Provider value={authValue}>
        <DrillSolver drillId={drillId} />
      </AuthContext.Provider>
    </MemoryRouter>
  )
}

function makeDrill(itemType: string): Drill {
  return {
    id: 'drill-1',
    tenant_id: 'tenant-1',
    author_id: 'teacher-1',
    curriculum_node_id: 'node-1',
    title: 'تمرین فصل اول',
    is_published: true,
    created_at: '2026-01-01T00:00:00Z',
    items: [
      {
        id: 'item-1',
        item_type: itemType,
        order_index: 0,
        prompt_json: {
          text: 'حاصل $2+2$ چند است؟',
          options: [
            { id: 'A', text: 'گزینه A' },
            { id: 'B', text: 'گزینه B' },
            { id: 'C', text: 'گزینه C' },
            { id: 'D', text: 'گزینه D' },
          ],
        },
      },
    ],
  }
}

describe('DrillSolver', () => {
  beforeEach(() => {
    mockedGetDrill.mockReset()
    mockedSubmitDrillItem.mockReset()
  })

  it('submits a wrong MCQ answer, shows the solution, and shows the Mistake Vault badge', async () => {
    mockedGetDrill.mockResolvedValue(makeDrill('mcq'))
    mockedSubmitDrillItem.mockResolvedValue({
      is_correct: false,
      solution: { explanation: 'پاسخ درست ۴ است.' },
      mistake_card_id: 'mistake-1',
    })

    renderSolver()

    expect(await screen.findByText(/حاصل/)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: 'گزینه B' })).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'گزینه B' }))
    fireEvent.click(screen.getByRole('button', { name: 'ثبت پاسخ' }))

    await waitFor(() => {
      expect(mockedSubmitDrillItem).toHaveBeenCalledWith('drill-1', 'item-1', {
        answer: 'B',
        error_tag: null,
      })
    })

    expect(await screen.findByText('پاسخ درست ۴ است.')).toBeInTheDocument()
    expect(screen.getByTestId('mistake-badge')).toHaveTextContent(
      'به دفتر خطا اضافه شد'
    )
    expect(screen.getByText('جواب اشتباه ✗')).toBeInTheDocument()
  })

  it('renders a True/False item and submits a boolean answer', async () => {
    mockedGetDrill.mockResolvedValue(makeDrill('true_false_trap'))
    mockedSubmitDrillItem.mockResolvedValue({
      is_correct: false,
      solution: { explanation: 'این گزاره نادرست است.' },
      mistake_card_id: null,
    })

    renderSolver()

    expect(await screen.findByText(/حاصل/)).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'غلط' }))
    fireEvent.click(screen.getByRole('button', { name: 'ثبت پاسخ' }))

    await waitFor(() => {
      expect(mockedSubmitDrillItem).toHaveBeenCalledWith('drill-1', 'item-1', {
        answer: false,
        error_tag: null,
      })
    })

    expect(await screen.findByText('این گزاره نادرست است.')).toBeInTheDocument()
    expect(screen.queryByTestId('mistake-badge')).not.toBeInTheDocument()
  })
})
