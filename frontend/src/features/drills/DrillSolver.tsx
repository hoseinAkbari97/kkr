import { useEffect, useState } from 'react'
import { useParams } from 'react-router-dom'
import { useAuthContext } from '../../context/AuthContext'
import {
  getDrill,
  submitDrillItem,
  type Drill,
  type DrillItem,
  type DrillOption,
  type DrillSolution,
} from '../../lib/api'
import { MathText } from '../../components/MathText'

interface DrillSolverProps {
  drillId?: string
}

interface NormalizedOption {
  value: string
  label: string
}

function normalizeOptions(options: DrillOption[] | undefined): NormalizedOption[] {
  if (!options || options.length === 0) {
    return ['A', 'B', 'C', 'D'].map((letter) => ({
      value: letter,
      label: `گزینه ${letter}`,
    }))
  }

  return options.map((option, index) => {
    const fallback = String.fromCharCode(65 + index)
    return {
      value: option.id ?? option.key ?? option.label ?? option.text ?? fallback,
      label: option.text ?? option.label ?? option.id ?? option.key ?? `گزینه ${fallback}`,
    }
  })
}

export function DrillSolver({ drillId }: DrillSolverProps) {
  const { user } = useAuthContext()
  const { drillId: paramId } = useParams<{ drillId: string }>()
  const actualDrillId = drillId || paramId || ''

  const [drill, setDrill] = useState<Drill | null>(null)
  const [currentItemIndex, setCurrentItemIndex] = useState(0)
  const [selectedAnswer, setSelectedAnswer] = useState<unknown>(null)
  const [showSolution, setShowSolution] = useState(false)
  const [feedback, setFeedback] = useState<'correct' | 'wrong' | null>(null)
  const [solution, setSolution] = useState<DrillSolution | null>(null)
  const [mistakeCardId, setMistakeCardId] = useState<string | null>(null)
  const [loading, setLoading] = useState(false)
  const [submitError, setSubmitError] = useState<string | null>(null)

  useEffect(() => {
    if (!actualDrillId || !user) return
    let cancelled = false

    setLoading(true)
    ;(async () => {
      try {
        const result = await getDrill(actualDrillId)
        if (cancelled) return
        setDrill(result)
        setCurrentItemIndex(0)
      } catch (error) {
        console.error('Failed to load drill', error)
        if (!cancelled) setDrill(null)
      } finally {
        if (!cancelled) setLoading(false)
      }
    })()

    return () => {
      cancelled = true
    }
  }, [actualDrillId, user])

  const resetItemState = () => {
    setSelectedAnswer(null)
    setShowSolution(false)
    setFeedback(null)
    setSolution(null)
    setMistakeCardId(null)
    setSubmitError(null)
  }

  const currentItem: DrillItem | null = drill?.items?.[currentItemIndex] ?? null

  const handleSubmit = async (answer: unknown, errorTag: string | null = null) => {
    if (!currentItem || !actualDrillId) return
    try {
      const response = await submitDrillItem(actualDrillId, currentItem.id, {
        answer,
        error_tag: errorTag,
      })
      setFeedback(response.is_correct ? 'correct' : 'wrong')
      setSolution(response.solution)
      setMistakeCardId(response.mistake_card_id)
      setShowSolution(true)
    } catch (error) {
      console.error('Submit error', error)
      setSubmitError('ارسال پاسخ ناموفق بود. دوباره تلاش کنید.')
    }
  }

  const goToNextItem = () => {
    resetItemState()
    setCurrentItemIndex((previous) => previous + 1)
  }

  if (!currentItem) {
    return (
      <div className="p-4 text-center text-gray-600" dir="rtl">
        {loading ? 'در حال بارگذاری تمرین…' : 'تمرینی برای نمایش وجود ندارد.'}
      </div>
    )
  }

  const prompt = currentItem.prompt_json ?? {}
  const promptText = typeof prompt.text === 'string' ? prompt.text : ''
  const options = normalizeOptions(prompt.options ?? prompt.choices)
  const isLastItem = currentItemIndex >= (drill?.items.length ?? 1) - 1

  return (
    <div className="p-4 space-y-4" dir="rtl">
      <h2 className="text-xl font-bold">تمرین {currentItemIndex + 1}</h2>

      <div className="mb-4">
        <MathText text={promptText} />
      </div>

      {currentItem.item_type === 'mcq' && (
        <div>
          {options.map((option) => (
            <button
              key={option.value}
              type="button"
              onClick={() => setSelectedAnswer(option.value)}
              aria-pressed={selectedAnswer === option.value}
              className={`w-full py-2 mb-2 rounded border transition-colors ${
                selectedAnswer === option.value
                  ? 'border-blue-500 bg-blue-50'
                  : 'border-gray-300 hover:border-blue-500'
              }`}
            >
              {option.label}
            </button>
          ))}
        </div>
      )}

      {currentItem.item_type === 'true_false_trap' && (
        <div className="flex gap-2">
          <button
            type="button"
            onClick={() => setSelectedAnswer(true)}
            aria-pressed={selectedAnswer === true}
            className={`flex-1 py-2 rounded border transition-colors ${
              selectedAnswer === true
                ? 'border-blue-500 bg-blue-50'
                : 'border-gray-300 hover:border-blue-500'
            }`}
          >
            درست
          </button>
          <button
            type="button"
            onClick={() => setSelectedAnswer(false)}
            aria-pressed={selectedAnswer === false}
            className={`flex-1 py-2 rounded border transition-colors ${
              selectedAnswer === false
                ? 'border-blue-500 bg-blue-50'
                : 'border-gray-300 hover:border-blue-500'
            }`}
          >
            غلط
          </button>
        </div>
      )}

      {currentItem.item_type === 'fill_blank' && (
        <div className="mb-4">
          <input
            type="text"
            value={typeof selectedAnswer === 'string' ? selectedAnswer : ''}
            onChange={(event) => setSelectedAnswer(event.target.value)}
            className="w-full py-2 border rounded px-3 focus:outline-none focus:ring-2 focus:ring-blue-500"
            placeholder="جواب خود را بنویسید"
          />
        </div>
      )}

      {currentItem.item_type === 'diagram_label' && (
        <div>
          <p>برچسب‌های نمودار را کامل کنید.</p>
        </div>
      )}

      <button
        type="button"
        onClick={() => void handleSubmit(selectedAnswer)}
        className="w-full py-2 bg-primary text-white rounded hover:bg-primary-dark transition-colors disabled:opacity-60"
        disabled={feedback !== null}
      >
        {feedback ? 'ارسال شده' : 'ثبت پاسخ'}
      </button>

      {submitError && (
        <p role="alert" className="text-red-600">
          {submitError}
        </p>
      )}

      {feedback && (
        <div role="status" className="p-3 rounded text-center space-y-2">
          <p>{feedback === 'correct' ? 'جواب صحیح ✓' : 'جواب اشتباه ✗'}</p>
          {showSolution && solution?.explanation && (
            <p className="text-gray-700">{solution.explanation}</p>
          )}
          {mistakeCardId && (
            <p
              data-testid="mistake-badge"
              className="inline-block px-3 py-1 rounded bg-amber-100 text-amber-800"
            >
              به دفتر خطا اضافه شد
            </p>
          )}
        </div>
      )}

      {feedback && !isLastItem && (
        <button
          type="button"
          onClick={goToNextItem}
          className="mt-2 py-1 px-3 border rounded hover:bg-gray-100 transition-colors"
        >
          تمرین بعدی
        </button>
      )}
    </div>
  )
}
