const BASE = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8000'

export type UUID = string

function authHeaders(): HeadersInit {
  const token = sessionStorage.getItem('token')
  return token ? { Authorization: `Bearer ${token}` } : {}
}

export interface BaleMiniAppPayload {
  tenantSlug: string
  initData: string
}

export interface UserOut {
  id: UUID
  tenant_id: UUID
  bale_user_id: number | null
  full_name: string
  role: string
}

export interface TokenResponse {
  access_token: string
  token_type: 'bearer'
  user: UserOut
}

export interface MeResponse {
  user: UserOut
  tenant_slug: string
}

export interface CurriculumNode {
  id: UUID
  parent_id: UUID | null
  node_type: string
  title_fa: string
  order_index: number
}

export interface CurriculumTreeNode extends CurriculumNode {
  children: CurriculumTreeNode[]
}

export interface DrillOption {
  id?: string
  key?: string
  label?: string
  text?: string
}

export interface DrillPromptJson {
  text?: string
  options?: DrillOption[]
  choices?: DrillOption[]
  [key: string]: unknown
}

export interface DrillSolution {
  explanation?: string
  correct_option?: string
  is_true?: boolean
  accepted_answers?: string[]
  [key: string]: unknown
}

export interface DrillItem {
  id: UUID
  item_type: string
  prompt_json: DrillPromptJson
  solution_json?: DrillSolution
  order_index: number
}

export interface Drill {
  id: UUID
  tenant_id: UUID
  author_id: UUID
  curriculum_node_id: UUID
  title: string
  is_published: boolean
  created_at: string
  items: DrillItem[]
}

/** Drill header returned by authoring/catalogue endpoints (no items). */
export interface DrillSummary {
  id: UUID
  tenant_id: UUID
  author_id: UUID
  curriculum_node_id: UUID
  title: string
  is_published: boolean
  created_at: string
}

/** Teacher dashboard row: drafts included plus the item count. */
export interface ManagedDrill extends DrillSummary {
  item_count: number
}

export interface DrillItemPayload {
  item_type: string
  prompt_json: Record<string, unknown>
  solution_json: Record<string, unknown>
  order_index?: number
}

export interface CreateDrillPayload {
  title: string
  curriculum_node_id: UUID
  is_published?: boolean
  items?: DrillItemPayload[]
}

export interface UpdateDrillPayload {
  title?: string
  is_published?: boolean
  curriculum_node_id?: UUID
}

export interface CohortWeaknessRow {
  curriculum_node_id: UUID
  title_fa: string
  total_mistakes: number
  due_mistakes: number
  affected_students: number
  avg_ease_factor: number
  error_tag_breakdown: Record<string, number>
}

export interface SubmitAnswer {
  answer: unknown
  error_tag: string | null
}

export interface SubmitResponse {
  is_correct: boolean
  solution: DrillSolution
  mistake_card_id: UUID | null
}

export interface MistakeCard {
  id: UUID
  tenant_id: UUID
  student_id: UUID
  curriculum_node_id: UUID | null
  source_type: string
  source_drill_item_id: UUID | null
  error_tag: string
  image_s3_key: string | null
  image_url: string | null
  question_text: string | null
  user_notes: string | null
  ease_factor: number
  interval_days: number
  repetitions: number
  next_review_at: string | null
  created_at: string
}

export interface DueMistakes {
  items: MistakeCard[]
  total: number
}

/** GET /api/v1/auth/me */
export async function getMe(): Promise<MeResponse> {
  const res = await fetch(`${BASE}/api/v1/auth/me`, { headers: authHeaders() })
  if (!res.ok) throw new Error('auth/me failed')
  return res.json()
}

/** POST /api/v1/auth/bale-miniapp */
export async function authBaleMiniApp(payload: BaleMiniAppPayload): Promise<TokenResponse> {
  const res = await fetch(`${BASE}/api/v1/auth/bale-miniapp`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({
      tenant_slug: payload.tenantSlug,
      init_data: payload.initData,
    }),
  })
  if (!res.ok) throw new Error('bale-miniapp failed')
  return res.json()
}

/** GET /api/v1/curriculum/tree */
export async function getCurriculumTree(): Promise<CurriculumTreeNode[]> {
  const res = await fetch(`${BASE}/api/v1/curriculum/tree`, { headers: authHeaders() })
  if (!res.ok) throw new Error('curriculum/tree failed')
  return res.json()
}

/** GET /api/v1/curriculum/nodes?parent_id=... */
export async function getCurriculumNodes(parentId?: string): Promise<CurriculumNode[]> {
  const url = parentId
    ? `${BASE}/api/v1/curriculum/nodes?parent_id=${parentId}`
    : `${BASE}/api/v1/curriculum/nodes`
  const res = await fetch(url, { headers: authHeaders() })
  if (!res.ok) throw new Error('curriculum/nodes failed')
  return res.json()
}

/** GET /api/v1/drills?curriculum_node_id=... */
export async function getDrills(curriculumNodeId?: string): Promise<Drill[]> {
  const url = curriculumNodeId
    ? `${BASE}/api/v1/drills?curriculum_node_id=${curriculumNodeId}`
    : `${BASE}/api/v1/drills`
  const res = await fetch(url, { headers: authHeaders() })
  if (!res.ok) throw new Error('drills failed')
  return res.json()
}

/** GET /api/v1/drills/:id */
export async function getDrill(drillId: string): Promise<Drill> {
  const res = await fetch(`${BASE}/api/v1/drills/${drillId}`, { headers: authHeaders() })
  if (!res.ok) throw new Error('drill detail failed')
  return res.json()
}

/** POST /api/v1/drills/:id/items/:itemId/submit */
export async function submitDrillItem(
  drillId: string,
  itemId: string,
  payload: SubmitAnswer
): Promise<SubmitResponse> {
  const res = await fetch(`${BASE}/api/v1/drills/${drillId}/items/${itemId}/submit`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...authHeaders() },
    body: JSON.stringify(payload),
  })
  if (!res.ok) throw new Error('drill submit failed')
  return res.json()
}

/** GET /api/v1/mistakes?... filter params */
export interface MistakeListParams {
  curriculum_node_id?: string
  error_tag?: string
  source_type?: string
  limit?: number
  offset?: number
}

export interface MistakeList {
  items: MistakeCard[]
  total: number
  limit: number
  offset: number
}

export async function getMistakes(params?: MistakeListParams): Promise<MistakeList> {
  const qs = new URLSearchParams()
  if (params?.curriculum_node_id) qs.append('curriculum_node_id', params.curriculum_node_id)
  if (params?.error_tag) qs.append('error_tag', params.error_tag)
  if (params?.source_type) qs.append('source_type', params.source_type)
  if (params?.limit) qs.append('limit', String(params.limit))
  if (params?.offset) qs.append('offset', String(params.offset))

  const url = `${BASE}/api/v1/mistakes${qs.toString() ? '?' + qs.toString() : ''}`
  const res = await fetch(url, { headers: authHeaders() })
  if (!res.ok) throw new Error('mistakes list failed')
  return res.json()
}

/** GET /api/v1/mistakes/due?limit=... */
export async function getDueMistakes(limit?: number): Promise<DueMistakes> {
  const url = limit
    ? `${BASE}/api/v1/mistakes/due?limit=${limit}`
    : `${BASE}/api/v1/mistakes/due`
  const res = await fetch(url, { headers: authHeaders() })
  if (!res.ok) throw new Error('due mistakes failed')
  return res.json()
}

/** POST /api/v1/mistakes */
export interface CreateMistakePayload {
  error_tag: string
  question_text?: string
  user_notes?: string
  image_s3_key?: string
}

export async function createMistake(payload: CreateMistakePayload): Promise<MistakeCard> {
  const res = await fetch(`${BASE}/api/v1/mistakes`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...authHeaders() },
    body: JSON.stringify(payload),
  })
  if (!res.ok) throw new Error('create mistake failed')
  return res.json()
}

/** POST /api/v1/mistakes/{cardId}/review */
export async function reviewMistake(cardId: string, qualityRating: number): Promise<MistakeCard> {
  const res = await fetch(`${BASE}/api/v1/mistakes/${cardId}/review`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...authHeaders() },
    body: JSON.stringify({ quality_rating: qualityRating }),
  })
  if (!res.ok) throw new Error('review mistake failed')
  return res.json()
}

/** DELETE /api/v1/mistakes/{cardId} */
export async function deleteMistake(cardId: string): Promise<{ ok: true }> {
  const res = await fetch(`${BASE}/api/v1/mistakes/${cardId}`, {
    method: 'DELETE',
    headers: authHeaders(),
  })
  if (!res.ok) throw new Error('delete mistake failed')
  return { ok: true }
}

/** Pre-signed upload: GET /api/v1/media/presign-upload */
export interface PresignUploadRequest {
  purpose: 'mistake_photo' | 'drill_asset'
  content_type: 'image/jpeg' | 'image/png' | 'image/webp'
}

export interface PresignUploadResponse {
  s3_key: string
  upload_url: string
  headers: { 'Content-Type': string }
  expires_in: number
}

export async function presignUpload(payload: PresignUploadRequest): Promise<PresignUploadResponse> {
  const res = await fetch(`${BASE}/api/v1/media/presign-upload`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...authHeaders() },
    body: JSON.stringify(payload),
  })
  if (!res.ok) throw new Error('presign-upload failed')
  return res.json()
}

/** Direct upload: PUT to the pre-signed URL */
export async function uploadFileToS3(
  uploadUrl: string,
  file: File,
  contentType: string
): Promise<void> {
  await fetch(uploadUrl, {
    method: 'PUT',
    headers: {
      'Content-Type': contentType,
    },
    body: file,
  })
  const headRes = await fetch(uploadUrl, { method: 'HEAD' })
  if (!headRes.ok) {
    throw new Error('S3 upload failed')
  }
}

// ---------------------------------------------------------------------------
// Teacher authoring & cohort analytics
// ---------------------------------------------------------------------------

/** GET /api/v1/drills/manage (teacher/admin) */
export async function getManagedDrills(): Promise<ManagedDrill[]> {
  const res = await fetch(`${BASE}/api/v1/drills/manage`, { headers: authHeaders() })
  if (!res.ok) throw new Error('managed drills failed')
  return res.json()
}

/** POST /api/v1/drills (teacher/admin) */
export async function createDrill(payload: CreateDrillPayload): Promise<Drill> {
  const res = await fetch(`${BASE}/api/v1/drills`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...authHeaders() },
    body: JSON.stringify(payload),
  })
  if (!res.ok) throw new Error('create drill failed')
  return res.json()
}

/** PATCH /api/v1/drills/:id (teacher/admin) */
export async function updateDrill(
  drillId: string,
  payload: UpdateDrillPayload
): Promise<DrillSummary> {
  const res = await fetch(`${BASE}/api/v1/drills/${drillId}`, {
    method: 'PATCH',
    headers: { 'Content-Type': 'application/json', ...authHeaders() },
    body: JSON.stringify(payload),
  })
  if (!res.ok) throw new Error('update drill failed')
  return res.json()
}

/** POST /api/v1/drills/:id/items (teacher/admin) */
export async function addDrillItem(
  drillId: string,
  payload: DrillItemPayload
): Promise<DrillItem> {
  const res = await fetch(`${BASE}/api/v1/drills/${drillId}/items`, {
    method: 'POST',
    headers: { 'Content-Type': 'application/json', ...authHeaders() },
    body: JSON.stringify(payload),
  })
  if (!res.ok) throw new Error('add drill item failed')
  return res.json()
}

/** DELETE /api/v1/drills/:id/items/:itemId (teacher/admin) */
export async function deleteDrillItem(drillId: string, itemId: string): Promise<void> {
  const res = await fetch(`${BASE}/api/v1/drills/${drillId}/items/${itemId}`, {
    method: 'DELETE',
    headers: authHeaders(),
  })
  if (!res.ok) throw new Error('delete drill item failed')
}

/** GET /api/v1/analytics/cohort-weakness (teacher/admin) */
export async function getCohortWeakness(): Promise<CohortWeaknessRow[]> {
  const res = await fetch(`${BASE}/api/v1/analytics/cohort-weakness`, {
    headers: authHeaders(),
  })
  if (!res.ok) throw new Error('cohort weakness failed')
  return res.json()
}
