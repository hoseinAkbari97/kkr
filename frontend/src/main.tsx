import { createRoot } from 'react-dom/client'
import {
  BrowserRouter as Router,
  Route,
  Routes,
  Outlet,
} from 'react-router-dom'
import { AuthProvider } from './context/AuthContext'
import { BottomNav } from './components/BottomNav'
import { Home } from './features/home/Home'
import { DrillSolver } from './features/drills/DrillSolver'
import { ReviewQueue } from './features/review/ReviewQueue'
import { MistakeVault } from './features/vault/MistakeVault'
import { RequireTeacher } from './features/teacher/RequireTeacher'
import { TeacherDrills } from './features/teacher/TeacherDrills'
import { TeacherAnalytics } from './features/teacher/TeacherAnalytics'
import 'katex/dist/katex.min.css'
import './index.css'

function AppLayout() {
  return (
    <div className="min-h-screen pb-20" dir="rtl">
      <Outlet />
      <BottomNav />
    </div>
  )
}

createRoot(document.getElementById('root') as HTMLElement).render(
  <Router>
    <AuthProvider>
      <Routes>
        <Route element={<AppLayout />}>
          <Route path="/" element={<Home />} />
          <Route path="/drills" element={<DrillSolver />} />
          <Route path="/drills/:drillId" element={<DrillSolver />} />
          <Route path="/review" element={<ReviewQueue />} />
          <Route path="/vault" element={<MistakeVault />} />
          <Route element={<RequireTeacher />}>
            <Route path="/teacher/drills" element={<TeacherDrills />} />
            <Route path="/teacher/analytics" element={<TeacherAnalytics />} />
          </Route>
        </Route>
      </Routes>
    </AuthProvider>
  </Router>
)
