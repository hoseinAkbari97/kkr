import { useEffect, useState } from 'react'
import { useAuthContext } from '../../context/AuthContext'
import { getMistakes } from '../../lib/api'
import { MathText } from '../../components/MathText'

export function MistakeVault() {
  const { user } = useAuthContext()
  const [cards, setCards] = useState<any[]>([])
  const [filterErrorTag, setFilterErrorTag] = useState<string | null>(null)
  const [filterSource, setFilterSource] = useState<string | null>(null)

  useEffect(() => {
    if (!user) return
    ;(async () => {
      try {
        const result = await getMistakes({
          limit: 50,
          ...(filterErrorTag && { error_tag: filterErrorTag }),
          ...(filterSource && { source_type: filterSource }),
        })
        setCards(result.items)
      } catch (e) {
        console.error('Failed to load mistakes', e)
      }
    })()
  }, [user, filterErrorTag, filterSource])

  return (
    <div className="p-4">
      <h2 className="text-2xl font-bold mb-6 rt">دفتر خطا</h2>

      <div className="mb-4 space-y-2">
        <select
          className="w-full py-2 border rounded"
          onChange={(e) => setFilterErrorTag(e.target.value || null)}
        >
          <option value=""> تمام برچسب‌ها</option>
          <option value="careless">فلت‌آوردی</option>
          <option value="conceptual_gap">فهیمه مفهومی</option>
        </select>

        <select
          className="w-full py-2 border rounded"
          onChange={(e) => setFilterSource(e.target.value || null)}
        >
          <option value=""> تمام منابع</option>
          <option value="manual_photo">تصاویر مanuál</option>
          <option value="drill_auto">آuto از Drill</option>
        </select>
      </div>

      <div className="space-y-4 max-h-96 overflow-y-auto">
        {cards.length === 0 ? (
          <p className="text-center text-gray-500">هیچ کارت خطایی یافت نشد</p>
        ) : (
          cards.map((card) => (
            <div key={card.id} className="p-3 rounded border border-gray-200">
              {card.image_s3_key && (
                <img
                  src={card.image_url || ''}
                  alt="mistake"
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
                className="mt-2 text-primary hover:text-primary-dark"
                onClick={() => void 0}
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
