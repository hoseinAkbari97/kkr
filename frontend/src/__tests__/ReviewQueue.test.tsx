import { beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { ReviewQueue } from '../features/review/ReviewQueue'
import {
  AuthContext,
  type AuthContextValue,
} from '../context/AuthContext'
import {
  getDueMistakes,
  reviewMistake,
  type MistakeCard,
  type UserOut,
} from '../lib/api'

vi.mock('../lib/api', () => ({
  getDueMistakes: vi.fn(),
  reviewMistake: vi.fn(),
}))

const mockedGetDueMistakes = vi.mocked(getDueMistakes)
const mockedReviewMistake = vi.mocked(reviewMistake)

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

function makeCard(id: string, questionText: string): MistakeCard {
  return {
    id,
    tenant_id: 'tenant-1',
    student_id: 'user-1',
    curriculum_node_id: null,
    source_type: 'drill_auto',
    source_drill_item_id: null,
    error_tag: 'conceptual_gap',
    image_s3_key: null,
    image_url: null,
    question_text: questionText,
    user_notes: null,
    ease_factor: 2.5,
    interval_days: 0,
    repetitions: 0,
    next_review_at: null,
    created_at: '2026-01-01T00:00:00Z',
  }
}

describe('ReviewQueue', () => {
  beforeEach(() => {
    mockedGetDueMistakes.mockReset()
    mockedReviewMistake.mockReset()
  })

  it('reveals the SM-2 rating bar, records ratings, advances cards, and shows the empty state', async () => {
    const firstCard = makeCard('card-1', 'اولین کارت خطا')
    const secondCard = makeCard('card-2', 'دومین کارت خطا')

    mockedGetDueMistakes.mockResolvedValue({
      items: [firstCard, secondCard],
      total: 2,
    })
    mockedReviewMistake.mockImplementation(async (cardId) =>
      cardId === firstCard.id ? firstCard : secondCard
    )

    render(
      <AuthContext.Provider value={authValue}>
        <ReviewQueue />
      </AuthContext.Provider>
    )

    expect(await screen.findByText('اولین کارت خطا')).toBeInTheDocument()
    expect(screen.queryByRole('button', { name: 'خوب بود' })).not.toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'نمایش پاسخ' }))
    expect(screen.getByRole('button', { name: 'خوب بود' })).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'خوب بود' }))

    await waitFor(() => {
      expect(mockedReviewMistake).toHaveBeenCalledWith('card-1', 4)
    })
    expect(await screen.findByText('دومین کارت خطا')).toBeInTheDocument()

    fireEvent.click(screen.getByRole('button', { name: 'نمایش پاسخ' }))
    fireEvent.click(screen.getByRole('button', { name: 'خوب بود' }))

    await waitFor(() => {
      expect(mockedReviewMistake).toHaveBeenCalledWith('card-2', 4)
    })

    expect(await screen.findByTestId('review-empty')).toBeInTheDocument()
    expect(
      screen.getByText('هیچ کارت خطایی برای مرور امروز وجود ندارد.')
    ).toBeInTheDocument()
  })
})
