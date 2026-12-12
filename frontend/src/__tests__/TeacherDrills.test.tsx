import { beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { MemoryRouter } from 'react-router-dom'
import { TeacherDrills } from '../features/teacher/TeacherDrills'
import { AuthContext, type AuthContextValue } from '../context/AuthContext'
import {
  addDrillItem,
  createDrill,
  getCurriculumTree,
  getManagedDrills,
  updateDrill,
  type CurriculumTreeNode,
  type Drill,
  type ManagedDrill,
  type UserOut,
} from '../lib/api'

vi.mock('../lib/api', () => ({
  getManagedDrills: vi.fn(),
  getCurriculumTree: vi.fn(),
  createDrill: vi.fn(),
  updateDrill: vi.fn(),
  addDrillItem: vi.fn(),
  presignUpload: vi.fn(),
  uploadFileToS3: vi.fn(),
}))

const mockedGetManagedDrills = vi.mocked(getManagedDrills)
const mockedGetCurriculumTree = vi.mocked(getCurriculumTree)
const mockedCreateDrill = vi.mocked(createDrill)
const mockedUpdateDrill = vi.mocked(updateDrill)
const mockedAddDrillItem = vi.mocked(addDrillItem)

const teacher: UserOut = {
  id: 'teacher-1',
  tenant_id: 'tenant-1',
  bale_user_id: 7,
  full_name: 'استاد آزمایشی',
  role: 'teacher',
}

const authValue: AuthContextValue = {
  user: teacher,
  loading: false,
  loginWithBale: vi.fn(),
  setJwtToken: vi.fn(),
  logout: vi.fn(),
}

const tree: CurriculumTreeNode[] = [
  {
    id: 'node-1',
    parent_id: null,
    node_type: 'subject',
    title_fa: 'ریاضی',
    order_index: 0,
    children: [],
  },
]

function makeManaged(overrides: Partial<ManagedDrill> = {}): ManagedDrill {
  return {
    id: 'drill-1',
    tenant_id: 'tenant-1',
    author_id: 'teacher-1',
    curriculum_node_id: 'node-1',
    title: 'تمرین فصل اول',
    is_published: false,
    created_at: '2026-01-01T00:00:00Z',
    item_count: 0,
    ...overrides,
  }
}

function makeDrill(): Drill {
  return {
    id: 'drill-1',
    tenant_id: 'tenant-1',
    author_id: 'teacher-1',
    curriculum_node_id: 'node-1',
    title: 'تمرین فصل اول',
    is_published: false,
    created_at: '2026-01-01T00:00:00Z',
    items: [],
  }
}

function renderPanel() {
  return render(
    <MemoryRouter>
      <AuthContext.Provider value={authValue}>
        <TeacherDrills />
      </AuthContext.Provider>
    </MemoryRouter>
  )
}

describe('TeacherDrills', () => {
  beforeEach(() => {
    mockedGetManagedDrills.mockReset()
    mockedGetCurriculumTree.mockReset()
    mockedCreateDrill.mockReset()
    mockedUpdateDrill.mockReset()
    mockedAddDrillItem.mockReset()
  })

  it('creates a drill and submits an item with a math prompt', async () => {
    mockedGetManagedDrills
      .mockResolvedValueOnce([])
      .mockResolvedValueOnce([makeManaged({ item_count: 1 })])
      .mockResolvedValue([makeManaged({ item_count: 1 })])
    mockedGetCurriculumTree.mockResolvedValue(tree)
    mockedCreateDrill.mockResolvedValue(makeDrill())
    mockedAddDrillItem.mockResolvedValue({
      id: 'item-1',
      item_type: 'mcq',
      prompt_json: { text: 'حاصل $2+2$ چیست؟' },
      solution_json: { correct_option: 'A' },
      order_index: 0,
    })

    renderPanel()

    expect(await screen.findByText('هنوز تمرینی نساخته‌اید.')).toBeInTheDocument()

    fireEvent.change(screen.getByLabelText('عنوان تمرین'), {
      target: { value: 'تمرین فصل اول' },
    })
    fireEvent.change(screen.getByLabelText('مبحث برنامه درسی'), {
      target: { value: 'node-1' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'ایجاد تمرین' }))

    await waitFor(() => {
      expect(mockedCreateDrill).toHaveBeenCalledWith({
        title: 'تمرین فصل اول',
        curriculum_node_id: 'node-1',
      })
    })

    expect(
      await screen.findByRole('button', { name: 'افزودن سؤال' })
    ).toBeInTheDocument()
    fireEvent.change(screen.getByLabelText(/متن سؤال/), {
      target: { value: 'حاصل $2+2$ چیست؟' },
    })
    fireEvent.click(screen.getByRole('button', { name: 'افزودن سؤال' }))

    await waitFor(() => {
      expect(mockedAddDrillItem).toHaveBeenCalledWith(
        'drill-1',
        expect.objectContaining({
          item_type: 'mcq',
          prompt_json: expect.objectContaining({
            text: 'حاصل $2+2$ چیست؟',
            options: [
              { id: 'A', text: '' },
              { id: 'B', text: '' },
              { id: 'C', text: '' },
              { id: 'D', text: '' },
            ],
          }),
          solution_json: expect.objectContaining({ correct_option: 'A' }),
        })
      )
    })
  })

  it('toggles publication for an existing drill', async () => {
    mockedGetManagedDrills.mockResolvedValue([makeManaged()])
    mockedGetCurriculumTree.mockResolvedValue(tree)
    mockedUpdateDrill.mockResolvedValue(
      makeManaged({ is_published: true })
    )

    renderPanel()

    const publish = await screen.findByRole('button', { name: 'انتشار' })
    fireEvent.click(publish)

    await waitFor(() => {
      expect(mockedUpdateDrill).toHaveBeenCalledWith('drill-1', {
        is_published: true,
      })
    })
    expect(await screen.findByRole('button', { name: 'لغو انتشار' })).toBeInTheDocument()
  })
})
