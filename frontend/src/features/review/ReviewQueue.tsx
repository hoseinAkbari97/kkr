import { useEffect, useState } from 'react'
import { useAuthContext } from '../../context/AuthContext'
import { getDueMistakes } from '../../lib/api'
import { MathText } from '../../components/MathText'

export function ReviewQueue() {
  const { user } = useAuthContext()
  const [cards, setCards] = useState<any[]>([])
  const [currentIndex, setCurrentIndex] = useState(0)
  const [quality, setQuality] = useState(0)

  useEffect(() => {
    if (!user) return
    ;(async () => {
      try {
        const result = await getDueMistakes(20)
        setCards(result.items)
      } catch (e) {
        console.error('Failed to load due mistakes', e)
      }
    })()
  }, [user])

  if (!user || cards.length === 0) {
    return (
      <div className="p-4 text-center">
        {cards.length === 0 && (
          <p className="text-gray-600">باید مراقبت کنید - کارت‌های خطا وجدانشده</p>
        )}
        <p>در حال بارگیری کارتهای Due...</p>
      </div>
    )
  }

  const currentCard = cards[currentIndex]

  const handleReview = async (rating: 1 | 3 | 4 | 5) => {
    try {
      await fetch(`/api/v1/mistakes/${currentCard.id}/review`, {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
          Authorization: `Bearer ${user.id}`,
        },
        body: JSON.stringify({ quality_rating: rating }),
      })
      // Advance to next card or show celebration
      if (currentIndex < cards.length - 1) {
        setCurrentIndex(prev => prev + 1)
        setQuality(0)
      } else {
        // Queue empty - celebration
      }
    } catch (e) {
      console.error('Review error', e)
    }
  }

  if (!currentCard) {
    return <div>در بارگیری کارت بازبینی...</div>
  }

  return (
    <div className="p-6 max-w-2xl mx-auto">
      <h2 className="text-2xl font-bold mb-6 rt">بازبینی امروز</h2>
      
      {/* Card content */}
      <div className="mb-6">
        {currentCard.image_s3_key && (
          <img
            src={currentCard.image_url || ''}
            alt="میکست fulfilled"
            className="w-full h-48 object-cover rounded mb-4"
          />
        )}
        <MathText text={currentCard.question_text || ''} />
      </div>

      {/* Error tag badge */}
      {currentCard.error_tag && (
        <span
          className="inline-block px-2 py-1 rounded text-xs mb-4"
          style={{ background: 'var(--primary)', color: 'white' }}
        >
          {currentCard.error_tag}
        </span>
      )}

      {/* Quality rating buttons */}
      <div className="mb-6">
        <button
          onClick={() => handleReview(1)}
          className={`px-4 py-2 rounded border mb-2 ${
            quality === 1 ? 'bg-primary text-white' : 'border-gray-300'
          }`}
          >فراموش کردم</button
        >
        <button
          onClick={() => handleReview(3)}
          className={`px-4 py-2 rounded border mb-2 ${
            quality === 3 ? 'bg-primary text-white' : 'border-gray-300'
          }`}
          >سخت بود</button
        >
        <button
          onClick={() => handleReview(4)}
          className={`px-4 py-2 rounded border mb-2 ${
            quality === 4 ? 'bg-primary text-white' : 'border-gray-300'
          }`}
          >خوب بود</button
        >
        <button
          onClick={() => handleReview(5)}
          className={`px-4 py-2 rounded border ${
            quality === 5 ? 'bg-primary text-white' : 'border-gray-300'
          }`}
          >خیلی آسان</button
        >
      </div>

      {currentIndex < cards.length - 1 && (
        <button
          onClick={() => setCurrentIndex(prev => prev + 1)}
          className="w-full py-3 bg-primary text-white rounded hover:bg-primary-dark transition-colors"
        >
          Proceed to next card
        </button>
      )}

      {currentIndex >= cards.length - 1 && (
        <p className="mt-6 text-center text-gray-500">
          excell! Queue empty
        </p>
      )}
    </div>
  )
}
