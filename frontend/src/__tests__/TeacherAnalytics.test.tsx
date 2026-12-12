import { beforeEach, describe, expect, it, vi } from 'vitest'
import { render, screen, within } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { TeacherAnalytics } from '../features/teacher/TeacherAnalytics'
import { getCohortWeakness } from '../lib/api'

vi.mock('../lib/api', () => ({
  getCohortWeakness: vi.fn(),
}))

const mockedGetCohortWeakness = vi.mocked(getCohortWeakness)

describe('TeacherAnalytics', () => {
  beforeEach(() => {
    mockedGetCohortWeakness.mockReset()
  })

  it('renders the RTL cohort weakness heatmap with severity colors', async () => {
    mockedGetCohortWeakness.mockResolvedValue([
      {
        curriculum_node_id: 'node-1',
        title_fa: 'ریاضی',
        total_mistakes: 10,
        due_mistakes: 6,
        affected_students: 4,
        avg_ease_factor: 2.35,
        error_tag_breakdown: { conceptual_gap: 7, careless: 3 },
      },
      {
        curriculum_node_id: 'node-2',
        title_fa: 'فیزیک',
        total_mistakes: 3,
        due_mistakes: 1,
        affected_students: 2,
        avg_ease_factor: 2.8,
        error_tag_breakdown: { formula_slip: 2, trap_wording: 1 },
      },
    ])

    render(
      <MemoryRouter>
        <TeacherAnalytics />
      </MemoryRouter>
    )

    const mathRow = await screen.findByTestId('weakness-row-node-1')
    const physicsRow = screen.getByTestId('weakness-row-node-2')

    expect(mathRow).toHaveAttribute('data-severity', 'high')
    expect(physicsRow).toHaveAttribute('data-severity', 'low')

    expect(within(mathRow).getByText('ریاضی')).toBeInTheDocument()
    expect(within(mathRow).getByText('10')).toBeInTheDocument()
    expect(within(mathRow).getByText('4')).toBeInTheDocument()
    expect(within(mathRow).getByText('2.35')).toBeInTheDocument()
    expect(within(mathRow).getByText('خلأ مفهومی')).toBeInTheDocument()

    expect(within(physicsRow).getByText('فیزیک')).toBeInTheDocument()
    expect(within(physicsRow).getByText('2.80')).toBeInTheDocument()
    expect(within(physicsRow).getByText('اشتباه در فرمول')).toBeInTheDocument()
  })

  it('shows an empty message when no mistakes are recorded', async () => {
    mockedGetCohortWeakness.mockResolvedValue([])

    render(
      <MemoryRouter>
        <TeacherAnalytics />
      </MemoryRouter>
    )

    expect(
      await screen.findByText(
        'هنوز خطای دسته‌بندی‌شده‌ای برای این مرکز ثبت نشده است.'
      )
    ).toBeInTheDocument()
  })
})
