import { useEffect, useMemo, useState, type ChangeEvent, type FormEvent } from 'react'
import { Link } from 'react-router-dom'
import { MathText } from '../../components/MathText'
import {
  addDrillItem,
  createDrill,
  getCurriculumTree,
  getManagedDrills,
  presignUpload,
  updateDrill,
  uploadFileToS3,
  type CurriculumTreeNode,
  type DrillItemPayload,
  type ManagedDrill,
} from '../../lib/api'

const ITEM_TYPES = [
  { value: 'mcq', label: 'چهارگزینه‌ای' },
  { value: 'true_false_trap', label: 'درست / غلط' },
  { value: 'fill_blank', label: 'جای خالی' },
  { value: 'diagram_label', label: 'برچسب نمودار' },
] as const

type ItemType = (typeof ITEM_TYPES)[number]['value']

const OPTION_LETTERS = ['A', 'B', 'C', 'D'] as const

const IMAGE_TYPES = ['image/jpeg', 'image/png', 'image/webp'] as const
type ImageContentType = (typeof IMAGE_TYPES)[number]

function isItemType(value: string): value is ItemType {
  return ITEM_TYPES.some((item) => item.value === value)
}

function isImageContentType(value: string): value is ImageContentType {
  return IMAGE_TYPES.some((type) => type === value)
}

function flattenNodes(
  nodes: CurriculumTreeNode[],
  depth = 0
): Array<{ id: string; label: string }> {
  return nodes.flatMap((node) => [
    { id: node.id, label: `${'— '.repeat(depth)}${node.title_fa}` },
    ...flattenNodes(node.children ?? [], depth + 1),
  ])
}

export function TeacherDrills() {
  const [drills, setDrills] = useState<ManagedDrill[]>([])
  const [tree, setTree] = useState<CurriculumTreeNode[]>([])
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [notice, setNotice] = useState<string | null>(null)

  const [createTitle, setCreateTitle] = useState('')
  const [createNodeId, setCreateNodeId] = useState('')
  const [selectedDrillId, setSelectedDrillId] = useState('')

  const [itemType, setItemType] = useState<ItemType>('mcq')
  const [promptText, setPromptText] = useState('')
  const [explanation, setExplanation] = useState('')
  const [options, setOptions] = useState<string[]>(['', '', '', ''])
  const [correctOption, setCorrectOption] = useState('A')
  const [isTrue, setIsTrue] = useState(true)
  const [acceptedAnswers, setAcceptedAnswers] = useState('')
  const [labelsJson, setLabelsJson] = useState('{}')
  const [imageKey, setImageKey] = useState('')
  const [uploading, setUploading] = useState(false)

  const nodeOptions = useMemo(() => flattenNodes(tree), [tree])

  const loadDrills = async () => {
    const list = await getManagedDrills()
    setDrills(list)
    return list
  }

  useEffect(() => {
    let cancelled = false
    ;(async () => {
      try {
        const [drillList, curriculumTree] = await Promise.all([
          getManagedDrills(),
          getCurriculumTree(),
        ])
        if (cancelled) return
        setDrills(drillList)
        setTree(curriculumTree)
      } catch (loadError) {
        console.error('Failed to load teacher drills', loadError)
        if (!cancelled) setError('بارگذاری تمرین‌ها ناموفق بود.')
      } finally {
        if (!cancelled) setLoading(false)
      }
    })()
    return () => {
      cancelled = true
    }
  }, [])

  const handleCreateDrill = async (event: FormEvent) => {
    event.preventDefault()
    if (!createTitle.trim() || !createNodeId) {
      setError('عنوان تمرین و مبحث برنامه درسی الزامی است.')
      return
    }
    setBusy(true)
    setError(null)
    setNotice(null)
    try {
      const created = await createDrill({
        title: createTitle.trim(),
        curriculum_node_id: createNodeId,
      })
      setCreateTitle('')
      setSelectedDrillId(created.id)
      await loadDrills()
      setNotice('تمرین ایجاد شد. حالا می‌توانید سؤال اضافه کنید.')
    } catch (createError) {
      console.error('Failed to create drill', createError)
      setError('ایجاد تمرین ناموفق بود.')
    } finally {
      setBusy(false)
    }
  }

  const handleTogglePublish = async (drill: ManagedDrill) => {
    setBusy(true)
    setError(null)
    try {
      const updated = await updateDrill(drill.id, {
        is_published: !drill.is_published,
      })
      setDrills((previous) =>
        previous.map((row) =>
          row.id === drill.id
            ? { ...row, is_published: updated.is_published }
            : row
        )
      )
    } catch (toggleError) {
      console.error('Failed to toggle drill', toggleError)
      setError('تغییر وضعیت انتشار ناموفق بود.')
    } finally {
      setBusy(false)
    }
  }

  const handleFileUpload = async (event: ChangeEvent<HTMLInputElement>) => {
    const file = event.target.files?.[0]
    if (!file) return
    if (!isImageContentType(file.type)) {
      setError('فقط تصویر JPEG، PNG یا WebP مجاز است.')
      return
    }

    setUploading(true)
    setError(null)
    try {
      const presigned = await presignUpload({
        purpose: 'drill_asset',
        content_type: file.type,
      })
      await uploadFileToS3(presigned.upload_url, file, file.type)
      setImageKey(presigned.s3_key)
      setNotice('تصویر با موفقیت بارگذاری شد.')
    } catch (uploadError) {
      console.error('Failed to upload drill asset', uploadError)
      setError('بارگذاری تصویر ناموفق بود.')
    } finally {
      setUploading(false)
    }
  }

  const buildItemPayload = (): DrillItemPayload | null => {
    if (!promptText.trim()) {
      setError('متن سؤال الزامی است.')
      return null
    }

    const selectedDrill = drills.find((drill) => drill.id === selectedDrillId)

    const prompt_json: Record<string, unknown> = { text: promptText.trim() }
    if (itemType === 'mcq') {
      prompt_json.options = options.map((text, index) => ({
        id: OPTION_LETTERS[index],
        text,
      }))
    }
    if (imageKey) {
      prompt_json.image_s3_key = imageKey
    }

    const solution_json: Record<string, unknown> = {}
    if (explanation.trim()) solution_json.explanation = explanation.trim()

    if (itemType === 'mcq') {
      solution_json.correct_option = correctOption
    } else if (itemType === 'true_false_trap') {
      solution_json.is_true = isTrue
    } else if (itemType === 'fill_blank') {
      solution_json.accepted_answers = acceptedAnswers
        .split(',')
        .map((answer) => answer.trim())
        .filter(Boolean)
    } else {
      try {
        solution_json.labels = JSON.parse(labelsJson)
      } catch {
        setError('برچسب‌های نمودار باید JSON معتبر باشند.')
        return null
      }
    }

    return {
      item_type: itemType,
      prompt_json,
      solution_json,
      order_index: selectedDrill?.item_count ?? 0,
    }
  }

  const handleAddItem = async (event: FormEvent) => {
    event.preventDefault()
    if (!selectedDrillId) {
      setError('ابتدا یک تمرین را انتخاب کنید.')
      return
    }
    const payload = buildItemPayload()
    if (!payload) return

    setBusy(true)
    setError(null)
    setNotice(null)
    try {
      await addDrillItem(selectedDrillId, payload)
      setPromptText('')
      setExplanation('')
      setOptions(['', '', '', ''])
      setAcceptedAnswers('')
      setLabelsJson('{}')
      setImageKey('')
      await loadDrills()
      setNotice('سؤال به تمرین اضافه شد.')
    } catch (itemError) {
      console.error('Failed to add drill item', itemError)
      setError('افزودن سؤال ناموفق بود.')
    } finally {
      setBusy(false)
    }
  }

  if (loading) {
    return (
      <div className="p-4 text-center text-gray-600" dir="rtl">
        در حال بارگذاری پنل استاد…
      </div>
    )
  }

  return (
    <main className="p-4 max-w-3xl mx-auto space-y-8" dir="rtl">
      <header className="flex items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">پنل استاد</h1>
          <p className="text-sm text-gray-600">
            تمرین بسازید، سؤال اضافه کنید و انتشار را مدیریت کنید.
          </p>
        </div>
        <Link
          to="/teacher/analytics"
          className="px-3 py-2 rounded border border-blue-200 text-blue-700 hover:bg-blue-50"
        >
          تحلیل ضعف کلاس
        </Link>
      </header>

      {error && (
        <p role="alert" className="p-3 rounded bg-red-50 text-red-700">
          {error}
        </p>
      )}
      {notice && (
        <p role="status" className="p-3 rounded bg-emerald-50 text-emerald-700">
          {notice}
        </p>
      )}

      <section className="p-4 border rounded space-y-4">
        <h2 className="text-lg font-bold">ایجاد تمرین جدید</h2>
        <form onSubmit={handleCreateDrill} className="space-y-3">
          <div>
            <label htmlFor="drill-title" className="block text-sm mb-1">
              عنوان تمرین
            </label>
            <input
              id="drill-title"
              type="text"
              value={createTitle}
              onChange={(event) => setCreateTitle(event.target.value)}
              className="w-full border rounded px-3 py-2"
              placeholder="مثلاً تمرین فصل اول ریاضی"
            />
          </div>
          <div>
            <label htmlFor="drill-node" className="block text-sm mb-1">
              مبحث برنامه درسی
            </label>
            <select
              id="drill-node"
              value={createNodeId}
              onChange={(event) => setCreateNodeId(event.target.value)}
              className="w-full border rounded px-3 py-2 bg-white"
            >
              <option value="">انتخاب مبحث…</option>
              {nodeOptions.map((node) => (
                <option key={node.id} value={node.id}>
                  {node.label}
                </option>
              ))}
            </select>
          </div>
          <button
            type="submit"
            disabled={busy}
            className="px-4 py-2 rounded bg-primary text-white hover:bg-primary-dark disabled:opacity-60"
          >
            ایجاد تمرین
          </button>
        </form>
      </section>

      <section className="space-y-3">
        <h2 className="text-lg font-bold">تمرین‌های من</h2>
        {drills.length === 0 ? (
          <p className="text-gray-600">هنوز تمرینی نساخته‌اید.</p>
        ) : (
          <ul className="space-y-2">
            {drills.map((drill) => (
              <li
                key={drill.id}
                className={`p-3 border rounded flex flex-wrap items-center gap-3 ${
                  selectedDrillId === drill.id ? 'border-blue-400 bg-blue-50' : ''
                }`}
              >
                <div className="flex-1 min-w-40">
                  <p className="font-medium">{drill.title}</p>
                  <p className="text-xs text-gray-500">
                    {drill.item_count} سؤال ·{' '}
                    {drill.is_published ? 'منتشرشده' : 'پیش‌نویس'}
                  </p>
                </div>
                <button
                  type="button"
                  onClick={() => setSelectedDrillId(drill.id)}
                  className="px-3 py-1 rounded border hover:bg-white"
                >
                  انتخاب
                </button>
                <button
                  type="button"
                  onClick={() => void handleTogglePublish(drill)}
                  disabled={busy}
                  className="px-3 py-1 rounded border hover:bg-white disabled:opacity-60"
                >
                  {drill.is_published ? 'لغو انتشار' : 'انتشار'}
                </button>
              </li>
            ))}
          </ul>
        )}
      </section>

      {selectedDrillId && (
        <section className="p-4 border rounded space-y-4">
          <h2 className="text-lg font-bold">افزودن سؤال</h2>
          <form onSubmit={handleAddItem} className="space-y-3">
            <div>
              <label htmlFor="item-type" className="block text-sm mb-1">
                نوع سؤال
              </label>
              <select
                id="item-type"
                value={itemType}
                onChange={(event) => {
                  const value = event.target.value
                  if (isItemType(value)) setItemType(value)
                }}
                className="w-full border rounded px-3 py-2 bg-white"
              >
                {ITEM_TYPES.map((type) => (
                  <option key={type.value} value={type.value}>
                    {type.label}
                  </option>
                ))}
              </select>
            </div>

            <div>
              <label htmlFor="item-prompt" className="block text-sm mb-1">
                متن سؤال (پشتیبانی از لاتک با $...$)
              </label>
              <textarea
                id="item-prompt"
                value={promptText}
                onChange={(event) => setPromptText(event.target.value)}
                rows={3}
                className="w-full border rounded px-3 py-2"
                placeholder="مثلاً حاصل $x^2 + 2x$ چیست؟"
              />
              {promptText && (
                <div className="mt-2 p-2 border rounded bg-gray-50">
                  <span className="text-xs text-gray-500">پیش‌نمایش:</span>
                  <MathText text={promptText} />
                </div>
              )}
            </div>

            {itemType === 'mcq' && (
              <div className="space-y-2">
                {options.map((option, index) => (
                  <div key={OPTION_LETTERS[index]}>
                    <label
                      htmlFor={`item-option-${OPTION_LETTERS[index]}`}
                      className="block text-sm mb-1"
                    >
                      گزینه {OPTION_LETTERS[index]}
                    </label>
                    <input
                      id={`item-option-${OPTION_LETTERS[index]}`}
                      type="text"
                      value={option}
                      onChange={(event) => {
                        const next = [...options]
                        next[index] = event.target.value
                        setOptions(next)
                      }}
                      className="w-full border rounded px-3 py-2"
                    />
                  </div>
                ))}
                <div>
                  <label htmlFor="item-correct" className="block text-sm mb-1">
                    گزینه صحیح
                  </label>
                  <select
                    id="item-correct"
                    value={correctOption}
                    onChange={(event) => setCorrectOption(event.target.value)}
                    className="w-full border rounded px-3 py-2 bg-white"
                  >
                    {OPTION_LETTERS.map((letter) => (
                      <option key={letter} value={letter}>
                        گزینه {letter}
                      </option>
                    ))}
                  </select>
                </div>
              </div>
            )}

            {itemType === 'true_false_trap' && (
              <div>
                <label htmlFor="item-true" className="block text-sm mb-1">
                  پاسخ درست است؟
                </label>
                <select
                  id="item-true"
                  value={isTrue ? 'true' : 'false'}
                  onChange={(event) => setIsTrue(event.target.value === 'true')}
                  className="w-full border rounded px-3 py-2 bg-white"
                >
                  <option value="true">درست</option>
                  <option value="false">غلط</option>
                </select>
              </div>
            )}

            {itemType === 'fill_blank' && (
              <div>
                <label htmlFor="item-accepted" className="block text-sm mb-1">
                  پاسخ‌های پذیرفته‌شده (با کاما جدا کنید)
                </label>
                <input
                  id="item-accepted"
                  type="text"
                  value={acceptedAnswers}
                  onChange={(event) => setAcceptedAnswers(event.target.value)}
                  className="w-full border rounded px-3 py-2"
                />
              </div>
            )}

            {itemType === 'diagram_label' && (
              <div>
                <label htmlFor="item-labels" className="block text-sm mb-1">
                  برچسب‌ها (JSON)
                </label>
                <textarea
                  id="item-labels"
                  value={labelsJson}
                  onChange={(event) => setLabelsJson(event.target.value)}
                  rows={3}
                  className="w-full border rounded px-3 py-2 font-mono text-sm"
                />
              </div>
            )}

            <div>
              <label htmlFor="item-explanation" className="block text-sm mb-1">
                توضیح پاسخ (اختیاری)
              </label>
              <textarea
                id="item-explanation"
                value={explanation}
                onChange={(event) => setExplanation(event.target.value)}
                rows={2}
                className="w-full border rounded px-3 py-2"
              />
            </div>

            <div>
              <label htmlFor="item-image" className="block text-sm mb-1">
                تصویر نمودار (اختیاری)
              </label>
              <input
                id="item-image"
                type="file"
                accept="image/jpeg,image/png,image/webp"
                onChange={(event) => void handleFileUpload(event)}
                className="block"
              />
              {uploading && <span className="text-xs text-gray-500">در حال بارگذاری…</span>}
              {imageKey && (
                <span className="block text-xs text-emerald-700 break-all">
                  {imageKey}
                </span>
              )}
            </div>

            <button
              type="submit"
              disabled={busy || uploading}
              className="px-4 py-2 rounded bg-primary text-white hover:bg-primary-dark disabled:opacity-60"
            >
              افزودن سؤال
            </button>
          </form>
        </section>
      )}
    </main>
  )
}
