import { useNavigate } from 'react-router-dom'
import { useAuthContext } from '../../context/AuthContext'
import { getDrill, submitDrillItem } from '../../lib/api'
import { MathText } from '../../components/MathText'
import { useParams } from 'react-router-dom'

export function DrillSolver({ drillId }: { drillId: string }) {
  const navigate = useNavigate()
  const { user } = useAuthContext()
  const { drillId: paramId } = useParams<{ drillId: string }>()
  const actualDrillId = drillId || paramId

  const [currentItemIndex, setCurrentItemIndex] = useState(0)
  const [currentItem, setCurrentItem] = useState<any | null>(null)
  const [showSolution, setShowSolution] = useState(false)
  const [feedback, setFeedback] = useState<'correct' | 'wrong' | null>(null)

  useEffect(() => {
    if (!actualDrillId || !user) return
    ;(async () => {
      try {
        const drill = await getDrill(actualDrillId)
        setCurrentItem(drill.items[0])
      } catch (e) {
        console.error('Failed to load drill', e)
      }
    })()
  }, [actualDrillId, user])

  const handleSubmit = async (answer: any, errorTag?: string) => {
    if (!currentItem) return
    try {
      const response = await submitDrillItem(
        actualDrillId,
        currentItem.id,
        { answer, error_tag: errorTag }
      )
      setFeedback(response.is_correct ? 'correct' : 'wrong')
      setShowSolution(true)
    } catch (e) {
      console.error('Submit error', e)
    }
  }

  if (!currentItem) {
    return <div>در بارگذاری drill...</div>
  }

  const getAnswer = (): any => {
    if (currentItem.item_type === 'mcq') return 'A'
    if (currentItem.item_type === 'true_false_trap') return 'correct'
    if (currentItem.item_type === 'fill_blank') return ''
    return null
  }

  return (
    <div className="p-4 space-y-4">
      <h2 className="text-xl font-bold rt">تمرین {currentItemIndex + 1}</h2>

      <div className="mb-4">
        <MathText text={currentItem.prompt_json?.text || ''} />
      </div>

      {currentItem.item_type === 'mcq' && (
        <div>
          <button className="w-full py-2 mb-2 rounded border hover:border-blue-500">گزینه A</button>
          <button className="w-full py-2 mb-2 rounded border hover:border-blue-500">گزینه B</button>
          <button className="w-full py-2 mb-2 rounded border hover:border-blue-500">گزینه C</button>
          <button className="w-full py-2 mb-2 rounded border hover:border-blue-500">گزینه D</button>
        </div>
      )}

      {currentItem.item_type === 'true_false_trap' && (
        <div>
          <button className="w-full py-2 rounded border hover:border-blue-500">درست</button>
          <button className="w-full py-2 rounded border hover:border-blue-500">غلط</button>
        </div>
      )}

      {currentItem.item_type === 'fill_blank' && (
        <div className="mb-4">
          <input
            type="text"
            className="w-full py-2 border rounded px-3 focus:outline-none focus:ring-2 focus:ring-blue-500"
            placeholder="جواب خود را بنویسید"
          />
        </div>
      )}

      {currentItem.item_type === 'diagram_label' && (
        <div>
          <p>ابراز چش्म</p>
        </div>
      )}

      <button
        onClick={() => handleSubmit(getAnswer())}
        className="w-full py-2 bg-primary text-white rounded hover:bg-primary-dark transition-colors"
        disabled={feedback !== null}
      >
        {feedback ? 'ارسال شده' : 'ثبت پاسخ'}
      </button>

      {feedback && (
        <div className="p-3 rounded text-center">
          {feedback === 'correct' ? 'جواب صحیح ✓' : 'جواب Wrong ✗'}
          {showSolution && <p>{currentItem.solution_json?.explanation || ''}</p>}
        </div>
      )}

      {currentItemIndex < (drill.items?.length || 1) - 1 && (
        <button
          onClick={() => setCurrentItemIndex(prev => prev + 1)}
          className="mt-2 py-1 px-3 border rounded hover:bg-gray-100 transition-colors"
        >
          فیلد بعدی
        </button>
      )}
    </div>
  )
}
