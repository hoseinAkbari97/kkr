import { useEffect, useState } from 'react'
import { useAuthContext } from '../../context/AuthContext'
import { getDueMistakes, reviewMistake, type MistakeCard } from '../../lib/api'
import { MathText } from '../../components/MathText'

type QualityRating = 1 | 3 | 4 | 5

const RATING_BUTTONS: Array<{ rating: QualityRating; label: string }> = [
  { rating: 1, label: 'فراموش کردم' },
  { rating: 3, label: 'سخت بود' },
  { rating: 4, label: 'خوب بود' },
  { rating: 5, label: 'خیلی آسان' },
]

export function ReviewQueue() {
  const { user } = useAuthContext()
  const [cards, setCards] = useState<MistakeCard[]>([])
  const [currentIndex, setCurrentIndex] = useState(0)
  const [revealed, setRevealed] = useState(false)
  const [loading, setLoading] = useState(true)
  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    if (!user) {
      setLoading(false)
      return
    }

    let cancelled = false
    setLoading(true)
    ;(async () => {
      try {
        const result = await getDueMistakes(20)
        if (cancelled) return
        const loadedCards = Array.isArray(result) ? result : result.items
        setCards(loadedCards)
        setCurrentIndex(0)
        setRevealed(false)
      } catch (loadError) {
        console.error('Failed to load due mistakes', loadError)
        if (!cancelled) setCards([])
      } finally {
        if (!cancelled) setLoading(false)
      }
    })()

    return () => {
      cancelled = true
    }
  }, [user])

  const currentCard = cards[currentIndex]
  const finished = !loading && cards.length > 0 && currentIndex >= cards.length

  const handleReview = async (rating: QualityRating) => {
    if (!currentCard || submitting) return
    setSubmitting(true)
    setError(null)
    try {
      await reviewMistake(currentCard.id, rating)
      setRevealed(false)
      setCurrentIndex((previous) => previous + 1)
    } catch (reviewError) {
      console.error('Review error', reviewError)
      setError('ثبت بازبینی ناموفق بود. دوباره تلاش کنید.')
    } finally {
      setSubmitting(false)
    }
  }

  if (loading) {
    return (
      <div className="p-4 text-center text-gray-600" dir="rtl">
        در حال بارگیری کارت‌های مرور…
      </div>
    )
  }

  if (!user || cards.length === 0 || finished) {
    return (
      <div
        data-testid="review-empty"
        className="p-6 text-center space-y-2"
        dir="rtl"
      >
        <h2 className="text-xl font-bold">بازبینی امروز</h2>
        <p className="text-gray-600">هیچ کارت خطایی برای مرور امروز وجود ندارد.</p>
        <p className="text-gray-500">همه کارت‌ها مرور شدند. آفرین!</p>
      </div>
    )
  }

  return (
    <div className="p-6 max-w-2xl mx-auto" dir="rtl">
      <h2 className="text-2xl font-bold mb-2">بازبینی امروز</h2>
      <p className="text-sm text-gray-500 mb-6">
        کارت {currentIndex + 1} از {cards.length}
      </p>

      <div className="mb-6 space-y-4">
        {currentCard.image_s3_key && currentCard.image_url && (
          <img
            src={currentCard.image_url}
            alt="تصویر کارت خطا"
            className="w-full h-48 object-cover rounded mb-4"
          />
        )}
        {currentCard.question_text ? (
          <MathText text={currentCard.question_text} />
        ) : (
          <p className="text-gray-700">
            این کارت به‌صورت خودکار از یک تمرین ثبت شده است.
          </p>
        )}
      </div>

      {currentCard.error_tag && (
        <span
          className="inline-block px-2 py-1 rounded text-xs mb-4 text-white"
          style={{ background: 'var(--primary, #2563eb)' }}
        >
          {currentCard.error_tag}
        </span>
      )}

      {!revealed && (
        <button
          type="button"
          onClick={() => setRevealed(true)}
          className="w-full py-3 bg-primary text-white rounded hover:bg-primary-dark transition-colors"
        >
          نمایش پاسخ
        </button>
      )}

      {revealed && (
        <div className="space-y-3">
          <p className="text-sm text-gray-500">پاسخ خود را چقدر به یاد آوردید؟</p>
          <div className="grid grid-cols-2 gap-2">
            {RATING_BUTTONS.map(({ rating, label }) => (
              <button
                key={rating}
                type="button"
                onClick={() => void handleReview(rating)}
                disabled={submitting}
                className="px-4 py-2 rounded border border-gray-300 hover:border-blue-500 disabled:opacity-60"
              >
                {label}
              </button>
            ))}
          </div>
        </div>
      )}

      {error && (
        <p role="alert" className="mt-4 text-red-600">
          {error}
        </p>
      )}
    </div>
  )
}
