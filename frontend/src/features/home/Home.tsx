import { Link } from 'react-router-dom'

const actions = [
  {
    title: 'تمرین‌های فعال',
    description: 'با سؤال‌های تشریحی و چهارگزینه‌ای خودت را بسنج.',
    to: '/drills',
  },
  {
    title: 'بازبینی امروز',
    description: 'کارت‌های خطای سررسیده را با SM-2 مرور کن.',
    to: '/review',
  },
  {
    title: 'دفتر خطا',
    description: 'اشتباه‌هایت را ببین و دسته‌بندی کن.',
    to: '/vault',
  },
]

export function Home() {
  return (
    <main className="p-6 max-w-2xl mx-auto space-y-6" dir="rtl">
      <div>
        <h1 className="text-3xl font-bold mb-2">کونکور</h1>
        <p className="text-gray-600">
          مرور هوشمند، تمرین فعال و دفتر خطا برای آمادگی کنکور.
        </p>
      </div>

      <div className="space-y-3">
        {actions.map((action) => (
          <Link
            key={action.to}
            to={action.to}
            className="block p-4 rounded border border-gray-200 hover:border-blue-500 transition-colors"
          >
            <h2 className="font-bold mb-1">{action.title}</h2>
            <p className="text-sm text-gray-600">{action.description}</p>
          </Link>
        ))}
      </div>
    </main>
  )
}
