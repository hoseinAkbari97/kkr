import { useEffect, useState } from 'react'
import { useAuthContext } from '../../context/AuthContext'
import { getMistakes, type MistakeCard } from '../../lib/api'
import { MathText } from '../../components/MathText'

export function MistakeVault() {
  const { user } = useAuthContext()
  const [cards, setCards] = useState<MistakeCard[]>([])
  const [filterErrorTag, setFilterErrorTag] = useState<string | null>(null)
  const [filterSource, setFilterSource] = useState<string | null>(null)

  useEffect(() => {
    if (!user) return
    let cancelled = false

    ;(async () => {
      try {
        const result = await getMistakes({
          limit: 50,
          ...(filterErrorTag && { error_tag: filterErrorTag }),
          ...(filterSource && { source_type: filterSource }),
        })
        if (!cancelled) setCards(result.items)
      } catch (error) {
        console.error('Failed to load mistakes', error)
        if (!cancelled) setCards([])
      }
    })()

    return () => {
      cancelled = true
    }
  }, [user, filterErrorTag, filterSource])

  return (
    <div className="p-4" dir="rtl">
      <h2 className="text-2xl font-bold mb-6">دفتر خطا</h2>

      <div className="mb-4 space-y-2">
        <select
          aria-label="فیلتر برچسب خطا"
          className="w-full py-2 border rounded"
          onChange={(event) => setFilterErrorTag(event.target.value || null)}
        >
          <option value="">تمام برچسب‌ها</option>
          <option value="careless">بی‌دقتی</option>
          <option value="conceptual_gap">خلأ مفهومی</option>
        </select>

        <select
          aria-label="فیلتر منبع خطا"
          className="w-full py-2 border rounded"
          onChange={(event) => setFilterSource(event.target.value || null)}
        >
          <option value="">تمام منابع</option>
          <option value="manual_photo">ثبت دستی با تصویر</option>
          <option value="drill_auto">ثبت خودکار از تمرین</option>
        </select>
      </div>

      <div className="space-y-4 max-h-96 overflow-y-auto">
        {cards.length === 0 ? (
          <p className="text-center text-gray-500">هیچ کارت خطایی یافت نشد</p>
        ) : (
          cards.map((card) => (
            <div key={card.id} className="p-3 rounded border border-gray-200">
              {card.image_s3_key && card.image_url && (
                <img
                  src={card.image_url}
                  alt="تصویر کارت خطا"
                  className="w-16 h-16 object-cover rounded mb-2"
                />
              )}
              <MathText text={card.question_text || ''} className="text-sm mb-2" />
              <span className="text-xs text-gray-500">
                {card.next_review_at
                  ? 'بازبینی: ' + new Date(card.next_review_at).toLocaleDateString('fa-IR')
                  : 'همیشگی'}
                {card.error_tag && ' • ' + card.error_tag}
              </span>
              <button
                type="button"
                className="mt-2 block text-primary hover:text-primary-dark"
                onClick={() => undefined}
              >
                جزئیات
              </button>
            </div>
          ))
        )}
      </div>
    </div>
  )
}
