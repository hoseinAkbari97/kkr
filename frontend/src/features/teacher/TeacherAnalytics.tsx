import { useEffect, useMemo, useState } from 'react'
import { Link } from 'react-router-dom'
import { getCohortWeakness, type CohortWeaknessRow } from '../../lib/api'

const ERROR_TAG_LABELS: Record<string, string> = {
  conceptual_gap: 'خلأ مفهومی',
  formula_slip: 'اشتباه در فرمول',
  trap_wording: 'تله عبارت',
  time_pressure: 'فشار زمان',
  careless: 'بی‌دقتی',
}

type Severity = 'high' | 'medium' | 'low'

const SEVERITY_CLASSES: Record<Severity, string> = {
  high: 'bg-red-100 text-red-900',
  medium: 'bg-amber-100 text-amber-900',
  low: 'bg-emerald-50 text-emerald-900',
}

const SEVERITY_LABELS: Record<Severity, string> = {
  high: 'بحرانی',
  medium: 'متوسط',
  low: 'کم',
}

function dominantErrorTag(row: CohortWeaknessRow): string {
  const entries = Object.entries(row.error_tag_breakdown)
  if (entries.length === 0) return '—'
  const [tag] = entries.sort((left, right) => right[1] - left[1])[0]
  return ERROR_TAG_LABELS[tag] ?? tag
}

export function TeacherAnalytics() {
  const [rows, setRows] = useState<CohortWeaknessRow[]>([])
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)

  useEffect(() => {
    let cancelled = false
    ;(async () => {
      try {
        const report = await getCohortWeakness()
        if (!cancelled) setRows(report)
      } catch (loadError) {
        console.error('Failed to load cohort weakness', loadError)
        if (!cancelled) setError('بارگذاری تحلیل ضعف کلاس ناموفق بود.')
      } finally {
        if (!cancelled) setLoading(false)
      }
    })()
    return () => {
      cancelled = true
    }
  }, [])

  const maxMistakes = useMemo(
    () => Math.max(1, ...rows.map((row) => row.total_mistakes)),
    [rows]
  )

  const severityFor = (row: CohortWeaknessRow): Severity => {
    const ratio = row.total_mistakes / maxMistakes
    if (ratio >= 2 / 3) return 'high'
    if (ratio >= 1 / 3) return 'medium'
    return 'low'
  }

  if (loading) {
    return (
      <div className="p-4 text-center text-gray-600" dir="rtl">
        در حال بارگذاری تحلیل ضعف کلاس…
      </div>
    )
  }

  return (
    <main className="p-4 max-w-5xl mx-auto space-y-6" dir="rtl">
      <header className="flex items-center justify-between gap-3">
        <div>
          <h1 className="text-2xl font-bold">تحلیل ضعف کلاس</h1>
          <p className="text-sm text-gray-600">
            مباحثی که بیشترین خطای دانش‌آموزان را دارند، به‌ترتیب شدت.
          </p>
        </div>
        <Link
          to="/teacher/drills"
          className="px-3 py-2 rounded border border-blue-200 text-blue-700 hover:bg-blue-50"
        >
          ساخت تمرین
        </Link>
      </header>

      {error && (
        <p role="alert" className="p-3 rounded bg-red-50 text-red-700">
          {error}
        </p>
      )}

      {rows.length === 0 ? (
        <p className="text-gray-600">
          هنوز خطای دسته‌بندی‌شده‌ای برای این مرکز ثبت نشده است.
        </p>
      ) : (
        <>
          <div className="flex flex-wrap gap-3 text-xs">
            <span className="px-2 py-1 rounded bg-red-100 text-red-900">
              بحرانی
            </span>
            <span className="px-2 py-1 rounded bg-amber-100 text-amber-900">
              متوسط
            </span>
            <span className="px-2 py-1 rounded bg-emerald-50 text-emerald-900">
              کم
            </span>
          </div>

          <div className="overflow-x-auto border rounded">
            <table className="w-full text-sm">
              <thead className="bg-gray-50 text-gray-700">
                <tr>
                  <th className="p-3 text-right">مبحث</th>
                  <th className="p-3 text-center">کل خطاها</th>
                  <th className="p-3 text-center">سررسیده</th>
                  <th className="p-3 text-center">دانش‌آموزان درگیر</th>
                  <th className="p-3 text-center">میانگین ضریب سهولت</th>
                  <th className="p-3 text-center">خطای غالب</th>
                </tr>
              </thead>
              <tbody>
                {rows.map((row) => {
                  const severity = severityFor(row)
                  return (
                    <tr
                      key={row.curriculum_node_id}
                      data-testid={`weakness-row-${row.curriculum_node_id}`}
                      data-severity={severity}
                      className={`border-t ${SEVERITY_CLASSES[severity]}`}
                    >
                      <td className="p-3 font-medium">
                        <span className="inline-block ms-2 rounded px-2 py-0.5 text-xs bg-white/60">
                          {SEVERITY_LABELS[severity]}
                        </span>
                        {row.title_fa}
                      </td>
                      <td className="p-3 text-center font-bold">
                        {row.total_mistakes}
                      </td>
                      <td className="p-3 text-center">{row.due_mistakes}</td>
                      <td className="p-3 text-center">{row.affected_students}</td>
                      <td className="p-3 text-center">
                        {row.avg_ease_factor.toFixed(2)}
                      </td>
                      <td className="p-3 text-center">
                        {dominantErrorTag(row)}
                      </td>
                    </tr>
                  )
                })}
              </tbody>
            </table>
          </div>
        </>
      )}
    </main>
  )
}
